"""Scoring, ranking and read-only journal access; page.py owns rendering."""
import hashlib

import json
import math
import os
from pathlib import Path
import statistics

import time
from datetime import datetime, timezone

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



