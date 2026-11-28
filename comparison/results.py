"""Journal-only, read-only live results. Run with python -m comparison.results."""
import hashlib
import html
import json
import math
import os
from pathlib import Path
import statistics
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
import fcntl

from .runner import SUBJECTS, CONTROLS, JournalError, project

MODELS = (*SUBJECTS, *CONTROLS)
VALID = {"pass", "model_failure"}
ACTIVE = {"loading", "ready", "running", "grading"}


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _speed(cell):
    value = cell.get("provisional", {}).get("decode_tps")
    return value if _number(value) and value > 0 else None


def _excluded(model):
    return (model.get("excluded") is True or model.get("status") == "excluded"
            or model.get("outcome") == "excluded" or bool(model.get("exclusion")))


def _pairs(stats, eligible):
    pairs, edges = [], {m: set() for m in eligible}
    for index, left in enumerate(eligible):
        for right in eligible[index + 1:]:
            a, b = stats[left], stats[right]
            gap = a["median"] - b["median"]
            counted = abs(gap) > a["spread"] and abs(gap) > b["spread"]
            winner, reason = None, "tied (equal or unavailable speed)"
            if counted:
                winner, reason = (left if gap > 0 else right), "counted score gap"
            elif a["decode_tps"] is not None and b["decode_tps"] is not None:
                speed_gap = a["decode_tps"] - b["decode_tps"]
                if speed_gap:
                    winner, reason = (left if speed_gap > 0 else right), "speed-decided"
            if winner:
                edges[winner].add(right if winner == left else left)
            pairs.append(dict(left=left, right=right, gap=gap, counted=counted,
                              winner=winner, reason=reason))
    # Transitive closure identifies every member of a directed cycle.
    reach = {m: set(v) for m, v in edges.items()}
    for middle in eligible:
        for start in eligible:
            if middle in reach[start]:
                reach[start].update(reach[middle])
    cycles = [m for m in eligible if m in reach[m]]
    tiers, remaining = [], set(eligible)
    if not cycles:
        while remaining:
            tier = [m for m in eligible if m in remaining
                    and not any(m in edges[n] for n in remaining)]
            if not tier:
                break
            tiers.append(tier)
            remaining.difference_update(tier)
    return pairs, cycles, tiers


def summary(events) -> dict[str, Any]:
    """Project events into matrix, provisional statistics and per-family comparisons.

    Final local tiers exist only when every non-excluded local required cell is
    sponsor-final and valid. Controls never participate in local comparisons.
    """
    events = list(events)
    state = project(events)
    indexed = {}
    for cell in state["cells"].values():
        key = (cell.get("model"), cell.get("family"), cell.get("level"), cell.get("replicate"))
        indexed.setdefault(key, []).append(cell)
    matrix, stats, metadata = {}, {"P": {}, "C": {}}, state["models"]
    for model in MODELS:
        matrix[model] = {}
        for family in ("P", "C"):
            rows, totals, complete, speeds = [], [0, 0, 0], True, []
            valid_count = 0
            for level in range(1, 17):
                row = []
                for replicate in range(1, 4):
                    matches = indexed.get((model, family, level, replicate), [])
                    cell = dict(matches[-1]) if matches else {}
                    phase, outcome = cell.get("state"), cell.get("outcome")
                    valid = outcome in VALID and phase in {"provisional", "final"}
                    final = valid and phase == "final" and len(matches) == 1
                    complete = complete and final
                    if valid:
                        valid_count += 1
                        totals[replicate - 1] += outcome == "pass"
                        speed = _speed(cell)
                        if speed is not None:
                            speeds.append(speed)
                    display = ("running" if phase in ACTIVE else
                               "not run" if phase in {None, "queued"} else
                               outcome or "pending_review")
                    if not cell and _excluded(metadata.get(model, {})):
                        display = "excluded"
                    cell.update(display=display, phase=phase or "not run",
                                duplicate_cells=len(matches) > 1)
                    row.append(cell)
                rows.append(row)
            matrix[model][family] = rows
            stats[family][model] = dict(totals=totals, median=statistics.median(totals),
                spread=max(totals) - min(totals), range=[min(totals), max(totals)],
                complete=complete, valid_cells=valid_count,
                decode_tps=statistics.median(speeds) if speeds else None,
                excluded=_excluded(metadata.get(model, {})))
    comparisons = {}
    for family in ("P", "C"):
        eligible = [m for m in SUBJECTS if not stats[family][m]["excluded"]]
        complete = bool(eligible) and all(stats[family][m]["complete"] for m in eligible)
        pairs, cycles, tiers = _pairs(stats[family], eligible)
        unanimous = complete and len({tuple(c["outcome"] for row in matrix[m][family]
            for c in row) for m in eligible}) == 1
        anchors = [level for level in range(1, 17) if complete and len({
            matrix[m][family][level - 1][r].get("outcome")
            for m in eligible for r in range(3)}) == 1]
        comparisons[family] = dict(complete=complete, provisional=not complete,
            pairs=pairs, cycles=cycles, unanimous=unanimous, anchors=anchors,
            final_tiers=tiers if complete and not cycles and not unanimous else None)
    timestamps = [e.get("timestamp") for e in events if _number(e.get("timestamp"))]
    return dict(matrix=matrix, stats=stats, comparisons=comparisons, models=metadata,
        state=state, events=events, elapsed=max(timestamps) - min(timestamps) if timestamps else 0,
        current=[c for c in state["cells"].values() if c.get("state") in ACTIVE],
        queue=[c for c in state["cells"].values() if c.get("state") == "queued"])


def _text(value):
    return html.escape(str(value), quote=True)


def _details(label, value):
    return ("<details><summary>" + _text(label) + "</summary><pre>" +
            _text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)) +
            "</pre></details>")


def render(events) -> str:
    """Return a self-contained HTML page; arbitrary journal data is text only."""
    data = summary(events)
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
        '<meta http-equiv="refresh" content="5"><meta name="viewport" content="width=device-width">',
        '<title>Comparison results</title><style>',
        'body{font:14px system-ui;margin:20px;background:#10151d;color:#e6edf3}',
        'table{border-collapse:collapse;margin-bottom:18px}th,td{border:1px solid #526071;padding:6px}',
        'pre{white-space:pre-wrap;overflow-wrap:anywhere}details{margin:5px 0}',
        '.pass{background:#154c35}.model_failure{background:#6b2635}',
        '.running{background:#25466c}.test_fault{background:#614623}',
        '.pending_review,.provisional{background:#563e68}.excluded{background:#393e46}',
        '.matrix{overflow-x:auto}.muted{color:#abb7c5}</style></head><body>',
        '<h1>Live comparison results</h1>',
        '<p>Read-only journal view · refresh 5 seconds. No inference or run control.</p>',
        '<p>States: not run; running (loading/ready/running/grading); pass; model failure; ',
        'test fault; pending sponsor review; excluded. Provisional outcomes are not final.</p>',
        '<p>Scores count every passed rung independently. Missing/fault/pending cells are ',
        'unresolved, not scored failures. Partial totals are lower bounds.</p>']
    out.append('<p>Journal-observed elapsed seconds: ' + _text(data['elapsed']) +
               ' · queued cells: ' + _text(len(data['queue'])) +
               ' · active cells: ' + _text(len(data['current'])) + '</p>')
    out.append(_details('Current model / task / replicate / last progress', data['current']))
    out.append(_details('Persisted queue (paused routes remain visible)', data['queue']))
    out.append(_details('Route pauses / notices and delivery confirmations',
                        {k: data['state'][k] for k in ('paused', 'notices')}))
    for family in ('P', 'C'):
        comparison = data['comparisons'][family]
        out.append('<h2>' + family + ' results ' +
                   ('(provisional — incomplete)' if not comparison['complete'] else '(complete)') + '</h2>')
        out.append('<table><tr><th>Model</th><th>Replicate totals / 16</th><th>Median</th>'
                   '<th>Spread / range</th><th>Scored decode tokens/s</th><th>Status</th></tr>')
        for model in MODELS:
            stat = data['stats'][family][model]
            status = ('control — outside local ranks' if model in CONTROLS else 'local subject')
            status += ('; excluded' if stat['excluded'] else
                       '; final' if stat['complete'] else '; incomplete / provisional')
            values = [model, stat['totals'], stat['median'],
                      str(stat['spread']) + ' / ' + str(stat['range']),
                      stat['decode_tps'] if stat['decode_tps'] is not None else 'unavailable', status]
            out.append('<tr>' + ''.join('<td>' + _text(v) + '</td>' for v in values) + '</tr>')
        out.append('</table>')
        if comparison['cycles']:
            out.append('<p>Pairwise cycle/conflict — no total order: ' +
                       _text(', '.join(comparison['cycles'])) + '</p>')
        if comparison['unanimous']:
            out.append('<p>Unanimous/non-discriminating family: ranking invalid.</p>')
        if comparison['final_tiers'] is None:
            out.append('<p>No final local ranks. Pairwise comparisons below are '
                       'provisional when required cells are incomplete.</p>')
        else:
            out.append(_details('Final local ordering layers (pairwise rules remain authoritative)',
                                comparison['final_tiers']))
        out.append('<p>Score gap counts only if strictly greater than BOTH spreads; '
                   'otherwise higher median scored-run decode speed decides, if available. '
                   'Controls are excluded. No cross-family overall ranking.</p>')
        out.append(_details('Pairwise counted gaps / speed-decided ordering / ties', comparison['pairs']))
        out.append(_details('Unanimous rung anchors', comparison['anchors']))
    for model in MODELS:
        out.append('<h2>' + _text(model) + (' (control)' if model in CONTROLS else '') + '</h2>')
        out.append(_details('Gate results / frozen setup / revision / exclusion evidence',
                            data['models'].get(model, {'status': 'not recorded'})))
        for family in ('P', 'C'):
            out.append('<h3>' + family + ' full rung × replicate matrix</h3><div class="matrix">'
                       '<table><tr><th>Rung</th><th>Replicate 1</th><th>Replicate 2</th>'
                       '<th>Replicate 3</th></tr>')
            for level, row in enumerate(data['matrix'][model][family], 1):
                out.append('<tr><th>' + family + str(level) + '</th>')
                for cell in row:
                    display = cell['display']
                    css = display if display in {'pass', 'model_failure', 'running',
                        'test_fault', 'pending_review', 'excluded'} else 'provisional'
                    title = display.replace('_', ' ')
                    if cell.get('state') == 'provisional':
                        title += ' (provisional; pending sponsor review)'
                    if display == 'running':
                        title += ' (' + str(cell['phase']) + ')'
                    if cell.get('duplicate_cells'):
                        title += ' — ambiguous duplicate cells'
                    out.append('<td class="' + css + '">' + _text(title))
                    if cell.get('cell_id'):
                        attempts = [data['state']['attempts'].get(a, {}) for a in cell.get('attempts', [])]
                        out.append(_details('Cell / setup / latency / evidence / retries',
                                            {'cell': cell, 'attempts': attempts}))
                    out.append('</td>')
                out.append('</tr>')
            out.append('</table></div>')
    out.append('<h2>Complete journal evidence</h2><p>All paths and URLs are inert text; '
               'no journal content is executed or fetched. Gate measurements do not substitute '
               'for scored-run speed. Elapsed time spans recorded timestamps, not a fabricated clock.</p>')
    for event in data['events']:
        out.append(_details(str(event.get('seq', '?')) + ' · ' + str(event.get('kind', '?')), event))
    out.append('</body></html>')
    return ''.join(out)


def read_events(path):
    """Validate a snapshot without creating, repairing, or modifying the journal."""
    try:
        with Path(path).open('rb') as handle:
            fcntl.flock(handle, fcntl.LOCK_SH)
            raw = handle.read()
    except FileNotFoundError:
        return []
    if raw and not raw.endswith(b'\n'):
        raise JournalError('Unterminated journal tail; runner recovery required (viewer is read-only)')
    events, previous = [], '0' * 64
    for line in raw.splitlines():
        try:
            event = json.loads(line)
            digest = event.pop('hash')
            encoded = json.dumps(event, sort_keys=True, separators=(',', ':'),
                                 ensure_ascii=False, allow_nan=False).encode('utf-8')
            if (event['seq'] != len(events) + 1 or event['prev'] != previous or
                    hashlib.sha256(encoded).hexdigest() != digest or
                    not isinstance(event['kind'], str) or not isinstance(event['data'], dict)):
                raise ValueError('chain mismatch')
            event['hash'] = digest
            previous = digest
            events.append(event)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise JournalError('Journal integrity failure; no results asserted') from exc
    return events


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) > 2:
        raise SystemExit('usage: python3 -m comparison.results [127.0.0.1 [PORT]]')
    host = args[0] if args else '127.0.0.1'
    try:
        port = int(args[1] if len(args) > 1 else os.environ.get('PORT', '18080'))
    except ValueError as exc:
        raise SystemExit('PORT must be an integer in 18080..18089') from exc
    if host != '127.0.0.1' or not 18080 <= port <= 18089:
        raise SystemExit('Only 127.0.0.1 and ports 18080..18089 are permitted')
    path = Path(os.environ.get('DATA', '.')) / 'journal.jsonl'

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path not in ('/', '/index.html'):
                self.send_error(404)
                return
            try:
                body, status = render(read_events(path)), 200
            except Exception as exc:
                body = render([]).replace('</body>', '<h2>Journal unavailable — fail closed</h2><pre>' +
                                          _text(str(exc)) + '</pre></body>')
                status = 503
            encoded = body.encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy',
                             "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(encoded)

    with ThreadingHTTPServer((host, port), Handler) as server:
        print(f'Read-only results: http://{host}:{port}/ (journal: {path})', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
