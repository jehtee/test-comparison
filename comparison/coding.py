"""C-family frozen fixtures, external differential checker and build-only gate.

No model/agent calls, tuning, pilot or scoring. Stdlib only.
"""
from __future__ import annotations
import argparse
import ast
import copy
import hashlib
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys
import time
from typing import Any

VERSION = "coding-v2-resize1"
OPERATIONS = [(1, "create", "resource, capacity"),
              (1, "reserve", "resource, reservation, amount, expires=None, expected=None"),
              (1, "release", "reservation, expected=None"),
              (3, "batch", "events"), (4, "apply", "event_id, event, expected=None"),
              (5, "cancel", "reservation, expected=None"),
              (6, "version", "resource, at=None"), (8, "snapshot", "candidate=None"),
              (9, "restore", "snapshot, events=None"),
              (10, "transfer", "source, target, amount, expected=None")]
CLAUSES = [
    "Create unique nonempty resource with nonnegative exact integer capacity; return capacity.",
    "Reserve debits available balance and returns remaining balance.",
    "Release active reservation credits once, marks released, returns balance.",
    "Reservation amount is positive exact integer and cannot exceed available balance.",
    "Reservations have globally unique nonempty IDs including terminal IDs; unknown resources fail.",
    "Independent resources conserve exact unbounded integers without rounding or cross-account effects.",
    "Reject bool, float and malformed names/arguments with ValueError('invalid').",
    "Every rejected operation leaves all observable state unchanged.",
    "Batch is atomic: any rejected member rolls back every earlier member.",
    "Batch returns a list of member results in execution order; empty batch returns [].",
    "Apply caches successful event results: identical ID/event returns a detached cached result without mutation.",
    "Reusing an event ID for a different event fails without mutation.",
    "Cancel active reservation credits once and records cancelled rather than released.",
    "Release/cancel of missing or terminal reservation fails, without further credit.",
    "Each successful create/reserve/finish increments that resource version once; reads do not.",
    "expected is None or an exact affected-resource version mapping; mismatch fails atomically.",
    "At C7+, each batch sorts members ascending by (order default 0, key default empty string).",
    "Equal batch sorting keys preserve input order; order is exact integer, key is string.",
    "Snapshot returns a detached complete state including history and idempotence cache.",
    "snapshot(candidate) validates the specified portable snapshot schema and returns a detached copy.",
    "Restore replaces all state with validated detached snapshot, atomically.",
    "Restore(snapshot, events) then executes batch(events); result equals replay on the saved state.",
    "Transfer atomically debits source and credits distinct target; positive integer, sufficient funds.",
    "Transfer increments both resource versions once and one global revision.",
    "Advance via apply/batch expires active reservations with expires <= time in reservation-ID order.",
    "Logical time is nondecreasing exact integer, expires must be strictly future at reserve time.",
    "Cancellation before expiry prevents later expiry credit or version changes for that reservation.",
    "Restore/replay preserves logical time and expiry status; advancing a restored state obeys the same boundaries.",
    "C13 permits recursively nested batches and rolls the entire outer batch back on any nested failure.",
    "Each nested batch independently applies stable ordering and returns nested result lists.",
    "version(resource, at=revision) reads the historical available balance, not current version/balance.",
    "Restore replaces history/revision; historical reads before creation or outside restored bounds fail.",
    "An idempotent retry after expiry returns its original result without recreating reservations or changing time.",
    "A failed batch rolls back successful inner apply caches, permitting retry of their IDs.",
    "Nested apply/transfer failures roll back balances, versions, history, clock and cache together.",
    "Restored replay of nested batches, expiry, transfers and duplicate events matches uninterrupted execution.",
]


def clause_ids(level):
    if type(level) is not int or not 1 <= level <= 16:
        raise ValueError("integer level 1..16 required")
    return [f"C{i:02}" for i in range(1, 2 * level + 5)]


def encoded(x):
    return (json.dumps(x, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def event(op, *args, **meta):
    return dict(op=op, args=list(args), **meta)


def call(op, *args):
    return [op, list(args)]


class Oracle:
    """Independent imperative oracle. No import/call of the reference ledger."""
    def __init__(self, level):
        self.level = level
        self.invariant_checks = 0
        self.state: dict[str, Any] = dict(balances={}, reservations={}, versions={}, clock=0,
                          revision=0, history=[{}], seen={})

    def run(self, op, args):
        before = copy.deepcopy(self.state)
        try:
            return self._execute(op, args)
        except (ValueError, TypeError, KeyError, IndexError):
            self.state = before
            raise ValueError("invalid") from None
        finally:
            try:
                self.validated(self.state)
            except ValueError as exc:
                raise RuntimeError("oracle state invariant failed") from exc
            self.invariant_checks += 1

    @staticmethod
    def integer(x):
        if type(x) is not int:
            raise ValueError("invalid")

    @staticmethod
    def name(x):
        if type(x) is not str or not x:
            raise ValueError("invalid")

    def touch(self, names):
        for n in names:
            self.state["versions"][n] += 1
        self.state["revision"] += 1
        self.state["history"].append(copy.deepcopy(self.state["balances"]))

    def expect(self, names, expected):
        if expected is not None:
            if self.level < 6 or type(expected) is not dict or set(expected) != set(names):
                raise ValueError("invalid")
            for n in names:
                self.integer(expected[n])
                if self.state["versions"][n] != expected[n]:
                    raise ValueError("invalid")

    def _execute(self, op, args):
        s = self.state
        b, r, v = s["balances"], s["reservations"], s["versions"]
        if op == "create":
            n, amount = args
            self.name(n)
            self.integer(amount)
            if n in b or amount < 0:
                raise ValueError("invalid")
            b[n], v[n] = amount, 0
            self.touch([n])
            return amount
        if op == "reserve":
            n, ident, amount, *options = args
            expiry = options[0] if options else None
            expected = options[1] if len(options) > 1 else None
            if len(options) > 2:
                raise ValueError("invalid")
            self.name(n)
            self.name(ident)
            self.integer(amount)
            if n not in b or ident in r or not 0 < amount <= b[n]:
                raise ValueError("invalid")
            self.expect([n], expected)
            if expiry is not None:
                self.integer(expiry)
                if self.level < 11 or expiry <= s["clock"]:
                    raise ValueError("invalid")
            r[ident] = [n, amount, expiry, "active"]
            b[n] -= amount
            self.touch([n])
            return b[n]
        if op in ("release", "cancel"):
            ident, *options = args
            if len(options) > 1:
                raise ValueError("invalid")
            self.name(ident)
            n, amount, expiry, status = r[ident]
            if status != "active":
                raise ValueError("invalid")
            self.expect([n], options[0] if options else None)
            b[n] += amount
            r[ident][3] = "released" if op == "release" else "cancelled"
            self.touch([n])
            return b[n]
        if op == "transfer":
            src, dst, amount, *options = args
            self.name(src)
            self.name(dst)
            self.integer(amount)
            if len(options) > 1 or src == dst or dst not in b or not 0 < amount <= b[src]:
                raise ValueError("invalid")
            self.expect([src, dst], options[0] if options else None)
            b[src] -= amount
            b[dst] += amount
            self.touch([src, dst])
            return [b[src], b[dst]]
        if op == "version":
            n, *options = args
            self.name(n)
            if n not in b or len(options) > 1:
                raise ValueError("invalid")
            at = options[0] if options else None
            if at is None:
                return v[n]
            self.integer(at)
            if self.level < 14 or not 0 <= at <= s["revision"]:
                raise ValueError("invalid")
            return s["history"][at][n]
        if op == "batch":
            events, = args
            if type(events) is not list:
                raise ValueError("invalid")
            if self.level >= 7:
                for e in events:
                    if type(e) is not dict or type(e.get("key", "")) is not str:
                        raise ValueError("invalid")
                    self.integer(e.get("order", 0))
                events = sorted(events, key=lambda e: (e.get("order", 0), e.get("key", "")))
            if self.level < 13 and any(type(e) is dict and e.get("op") == "batch" for e in events):
                raise ValueError("invalid")
            return [self.dispatch(e) for e in events]
        if op == "apply":
            ident, e, *options = args
            self.name(ident)
            if len(options) > 1:
                raise ValueError("invalid")
            if ident in s["seen"]:
                old, result = s["seen"][ident]
                if encoded(old) != encoded(e):
                    raise ValueError("invalid")
                return copy.deepcopy(result)
            if options and options[0] is not None:
                if type(options[0]) is not dict:
                    raise ValueError("invalid")
                self.expect(list(options[0]), options[0])
            result = self.dispatch(e)
            s["seen"][ident] = [copy.deepcopy(e), copy.deepcopy(result)]
            return result
        if op == "advance":
            t, = args
            self.integer(t)
            if t < s["clock"]:
                raise ValueError("invalid")
            s["clock"] = t
            for ident in sorted(r):
                n, amount, expiry, status = r[ident]
                if status == "active" and expiry is not None and expiry <= t:
                    b[n] += amount
                    r[ident][3] = "expired"
                    self.touch([n])
            return t
        if op == "snapshot":
            if not args or args == [None]:
                return copy.deepcopy(s)
            candidate, = args
            return self.validated(candidate)
        if op == "restore":
            candidate, *options = args
            if len(options) > 1:
                raise ValueError("invalid")
            self.state = self.validated(candidate)
            return self.run("batch", [options[0] if options and options[0] is not None else []])
        raise ValueError("invalid")

    def dispatch(self, e):
        if type(e) is not dict or not {"op", "args"} <= set(e) or set(e) - {"op", "args", "order", "key"}:
            raise ValueError("invalid")
        self.integer(e.get("order", 0))
        if type(e.get("key", "")) is not str:
            raise ValueError("invalid")
        allowed = {name for threshold, name, _ in OPERATIONS if threshold <= self.level}
        allowed -= {"snapshot", "restore", "version"}
        if self.level >= 11:
            allowed.add("advance")
        if type(e["op"]) is not str or e["op"] not in allowed or type(e["args"]) is not list:
            raise ValueError("invalid")
        return self.run(e["op"], e["args"])

    def validated(self, c):
        # Independently structured schema check, intentionally not reference code.
        if type(c) is not dict or set(c) != {"balances", "versions", "reservations", "seen", "clock", "revision", "history"}:
            raise ValueError("invalid")
        if any(type(c[k]) is not dict for k in ["balances", "versions", "reservations", "seen"]):
            raise ValueError("invalid")
        if any(type(c[k]) is not int or c[k] < 0 for k in ["clock", "revision"]):
            raise ValueError("invalid")
        if c["balances"].keys() != c["versions"].keys():
            raise ValueError("invalid")
        for n in c["balances"]:
            self.name(n)
            for field, minimum in [("balances", 0), ("versions", 1)]:
                self.integer(c[field][n])
                if c[field][n] < minimum:
                    raise ValueError("invalid")
        for ident, row in c["reservations"].items():
            self.name(ident)
            if type(row) is not list or len(row) != 4:
                raise ValueError("invalid")
            n, amount, expiry, status = row
            if n not in c["balances"] or type(amount) is not int or amount <= 0:
                raise ValueError("invalid")
            if status not in ["active", "released", "cancelled", "expired"]:
                raise ValueError("invalid")
            if expiry is not None and (type(expiry) is not int or self.level < 11 or expiry < 0 or (status == "active" and expiry <= c["clock"])):
                raise ValueError("invalid")
        h = c["history"]
        if type(h) is not list or len(h) != c["revision"] + 1 or h[0] != {} or h[-1] != c["balances"]:
            raise ValueError("invalid")
        for row in h:
            if type(row) is not dict or not row.keys() <= c["balances"].keys():
                raise ValueError("invalid")
            if any(type(x) is not int or x < 0 for x in row.values()):
                raise ValueError("invalid")
        for ident, pair in c["seen"].items():
            self.name(ident)
            if type(pair) is not list or len(pair) != 2 or type(pair[0]) is not dict:
                raise ValueError("invalid")
        return copy.deepcopy(c)


def scenarios(level, seed=23017):
    """One independently labelled witness per clause plus seeded mixed workloads."""
    c = lambda n, a: call("create", n, a)
    def r(ident, a: Any = 2):
        return call("reserve", "a", ident, a)
    base = [c("a", 10)]
    reserve = event("reserve", "a", "r", 2)
    advance = lambda t: call("apply", "time" + str(t), event("advance", t))
    save = call("$save", "saved")
    restore = call("restore", {"$ref": "saved"})
    snap = call("snapshot")
    cases = [
        [c("a", -1), c("a", 0), c("a", 1)],
        base + [r("r", 4), call("release", "r")],
        base + [r("r"), call("release", "r"), r("s", 10)],
        base + [r("zero", 0), r("large", 11), r("ok", 10)],
        base + [r("r"), r("r"), call("reserve", "missing", "x", 1), call("release", "r"), r("r")],
        [c("a", 10**40 + 7), c("b", 3), call("reserve", "a", "r", 10**40), call("release", "r"), call("reserve", "b", "s", 3)],
        [c("a", True), c("a", 1.0), c("", 1), c("a", 10), r("b", True), r("f", 1.0)],
        base + [r("r"), r("bad", 99), call("release", "r"), r("final", 10)],
        base + [call("batch", [reserve, event("reserve", "a", "bad", 99)]), r("r", 10)],
        base + [call("batch", []), call("batch", [reserve, event("release", "r")])],
        base + [call("apply", "id", reserve), call("apply", "id", reserve), call("release", "r")],
        base + [call("apply", "id", reserve), call("apply", "id", event("release", "r")), call("release", "r")],
        base + [r("r"), call("cancel", "r"), r("s", 10)],
        base + [r("r"), call("cancel", "r"), call("cancel", "r"), call("release", "r"), call("release", "missing"), r("s", 10)],
        base + [call("version", "a"), r("r"), call("version", "a"), call("release", "r"), call("version", "a")],
        base + [call("reserve", "a", "r", 2, None, {"a": 0}), call("reserve", "a", "r", 2, None, {"a": 1}), call("release", "r", {"a": 1}), call("version", "a")],
        base + [call("batch", [event("release", "r", order=2), event("reserve", "a", "r", 3, order=1)])],
        base + [call("batch", [event("reserve", "a", "r", 3), event("release", "r")])],
        base + [save, call("$mutate", "saved", "balances", "a", 999), snap],
        base + [call("snapshot", {}), call("snapshot", {"balances": {}}), snap],
        base + [save, r("r"), restore, snap],
        base + [save, r("r"), call("restore", {"$ref": "saved"}, [reserve]), snap],
        base + [c("b", 0), call("transfer", "a", "b", 3), call("transfer", "a", "b", 99), snap],
        base + [c("b", 0), call("transfer", "a", "b", 3), call("version", "a"), call("version", "b"), snap],
        base + [call("reserve", "a", "r", 3, 5), advance(4), advance(5), snap],
        base + [advance(3), advance(2), call("reserve", "a", "r", 2, 3), snap],
        base + [call("reserve", "a", "r", 3, 5), call("cancel", "r"), advance(5), snap],
        base + [call("reserve", "a", "r", 3, 5), advance(4), save, advance(5), restore, advance(5), snap],
        base + [call("batch", [reserve, event("batch", [event("reserve", "a", "x", 99)])]), snap],
        base + [call("batch", [event("batch", [event("release", "r", order=2), event("reserve", "a", "r", 3, order=1)])]), snap],
        base + [r("r"), call("release", "r"), call("version", "a", 1), call("version", "a", 2)],
        base + [save, r("r"), restore, call("version", "a", 2), call("version", "a", 0), snap],
        base + [call("apply", "id", event("reserve", "a", "r", 3, 5)), advance(5), call("apply", "id", event("reserve", "a", "r", 3, 5)), snap],
        base + [call("batch", [event("apply", "id", reserve), event("reserve", "a", "bad", 99)]), call("apply", "id", reserve), snap],
        base + [c("b", 0), call("batch", [event("apply", "id", event("transfer", "a", "b", 3)), event("batch", [event("advance", 4), event("reserve", "a", "bad", 99)])]), snap],
        base + [c("b", 0), save, call("restore", {"$ref": "saved"}, [event("batch", [event("apply", "id", reserve), event("transfer", "a", "b", 3)]), event("advance", 5), event("apply", "id", reserve)]), snap],
    ]
    result = [{"id": ident, "kind": "clause", "calls": cases[i]} for i, ident in enumerate(clause_ids(level))]
    boundaries = base + [c("b", 0), c("a", 0)]
    for value in [None, True, False, 1.5, "2", [], {}, -1, 0, 11]:
        boundaries += [call("reserve", "a", "boundary", value)]
    boundaries += [call("reserve", "a", "all", 10), call("release", "all"), call("release", "all")]
    if level >= 3:
        boundaries += [call("batch", None), call("batch", [{}]), call("batch", [event("bad")])]
    if level >= 4:
        boundaries += [call("apply", "", reserve), call("apply", "unknown-version", reserve, {"missing": 0})]
    if level >= 6:
        boundaries += [call("reserve", "a", "v", 1, None, {}), call("reserve", "a", "v", 1, None, {"a": True}), call("version", "missing")]
    if level >= 7:
        boundaries += [call("batch", [event("release", "all", order=True)]), call("batch", [event("release", "all", key=0)])]
    if level >= 8:
        initial = Oracle(level).state
        invalid_snapshots = [{}, [], None]
        # None requests a current snapshot; every other malformed field rejects.
        for field, values in {"balances": [[], {"x": -1}], "versions": [[], {"x": True}],
                              "reservations": [{"r": ["x", 1, None, "active"]}],
                              "clock": [-1, True], "revision": [-1, True],
                              "history": [[], [{} , {}]], "seen": [{"id": []}]}.items():
            for value in values:
                bad = copy.deepcopy(initial)
                bad[field] = value
                invalid_snapshots.append(bad)
        boundaries += [call("snapshot", x) for x in invalid_snapshots]
        if level >= 9:
            boundaries += [call("restore", x) for x in invalid_snapshots if x is not None]
    if level >= 10:
        boundaries += [call("transfer", "a", "a", 1), call("transfer", "a", "b", 0), call("transfer", "a", "missing", 1), call("transfer", "a", "b", True)]
    if level >= 11:
        boundaries += [advance(0), call("reserve", "a", "expired", 1, 0), call("reserve", "a", "future", 1, 1), advance(1), advance(1), advance(0)]
    if level >= 14:
        boundaries += [call("version", "a", -1), call("version", "a", 10**9), call("version", "a", True)]
    result.append({"id": "boundaries", "kind": "boundary", "calls": boundaries})
    rng = random.Random(seed)
    for j in range(4):
        seq = [c("a", 100), c("b", 50)]
        for i in range(32):
            ident = f"r{rng.randrange(12)}"
            op = rng.choice(["reserve", "release"] + (["cancel"] if level >= 5 else []) + (["transfer"] if level >= 10 else []))
            next_call = call(op, "a", ident, rng.randrange(-1, 30)) if op == "reserve" else call(op, "a", "b", rng.randrange(-1, 30)) if op == "transfer" else call(op, ident)
            if level >= 11 and i % 5 == 0:
                next_call = call("reserve", "a", ident, rng.randrange(1, 20), i + 2)
            if level >= 4 and i % 3 == 0:
                wrapped = event(next_call[0], *next_call[1])
                next_call = call("apply", f"generated-{i}", wrapped)
            if level >= 13 and i % 7 == 0:
                next_call = call("batch", [event("batch", [event(next_call[0], *next_call[1])])])
            seq.append(next_call)
            if level >= 4 and i % 3 == 0:
                seq.append(copy.deepcopy(next_call))
            if level >= 11 and i % 4 == 0:
                seq.append(call("apply", f"tick-{i}", event("advance", i)))
        if level >= 8:
            seq += [save, snap]
        if level >= 9:
            seq += [call("restore", {"$ref": "saved"}, [event("reserve", "a", "replayed", 1)]), snap]
        if level >= 14:
            seq += [call("version", "a", 1), call("version", "a", 3)]
        result.append({"id": f"seed:{seed}:{j}", "kind": "seeded", "calls": seq})
    # Event args are the contract's portable event format, not Python calls.
    # Direct hidden API calls use keywords for every optional parameter.
    signatures = dict(api_signatures(level, full=True))
    for case in result:
        converted = []
        for op, args in case['calls']:
            kwargs = {}
            if op in signatures:
                parameters = signatures[op].split(', ')
                required = sum('=' not in p for p in parameters)
                kwargs = {p.split('=')[0]: value
                          for p, value in zip(parameters[required:], args[required:])}
                args = args[:required]
                if op == 'reserve' and level < 11:
                    kwargs.pop('expires', None)
                if op == 'apply' and level < 6 and kwargs:
                    # Exercise the same invalid unknown-resource operation without
                    # naming an expected parameter absent from this level's API.
                    args[1] = event('reserve', 'missing', 'r', 2)
                    kwargs = {}
            converted.append([op, args, kwargs])
        case['calls'] = converted
    return result


# Explicit semantic source edits; interaction clauses may reuse a primitive bug.
MUTATIONS = {
    "C01": ('capacity < 0 or resource', 'capacity <= 0 or resource'),
    "C02": ('-= amount  # C02', '+= amount  # C02'),
    "C03": ('+= r[1]  # C03', '+= 0  # C03'),
    "C04": ('if amount <= 0 or amount > self._s["balances"][resource]:  # C04', 'if amount < 0 or amount > self._s["balances"][resource]:  # C04'),
    "C05": ('if reservation in self._s["reservations"]:', 'if False:'),
    "C06": ('= capacity  # C06', '= int(float(capacity))  # C06'),
    "C07": ('if type(x) is not int:', 'if not isinstance(x, int):'),
    "C08": ('self._s = before  # C08', 'self._s = before; self._s["balances"] = {n: v - 1 for n, v in before["balances"].items()}  # C08'),
    "C09": ('return self._atomic(run)  # C09', 'return run()  # C09'),
    "C10": ('return results  # C10', 'return list(reversed(results))  # C10'),
    "C11": ('return deepcopy(seen[event_id][1])  # C11', 'return self._event(event)  # C11'),
    "C12": ('if dumps(seen[event_id][0], sort_keys=True) != dumps(event, sort_keys=True):', 'if False:'),
    "C13": ('lambda: self._finish(reservation, "cancelled", expected)', 'lambda: 0'),
    "C14": ('r is None or r[3] != "active"', 'r is None'),
    "C15": ('+= 1  # C15', '+= 0  # C15'),
    "C16": ('if expected[n] != self._s["versions"][n]:', 'if False:'),
    "C17": ('ordered.sort(key=lambda e: (e.get("order", 0), e.get("key", "")))', 'ordered = list(ordered)'),
    "C18": ('[self._event(e) for e in ordered]  # C18', '[self._event(e) for e in reversed(ordered)]  # C18'),
    "C19": ('return deepcopy(self._s)  # C19', 'return self._s  # C19'),
    "C20": ('return self._validate(candidate)  # C20', 'return deepcopy(candidate)  # C20'),
    "C21": ('self._s = self._validate(snapshot)  # C21', 'self._validate(snapshot)  # C21'),
    "C22": ('self.batch([] if events is None else events)  # C22', 'self.batch([])  # C22'),
    "C23": ('-= amount  # C23', '-= 0  # C23'),
    "C24": ('self._touch([source, target])  # C24', 'self._touch([source])  # C24'),
    "C25": ('r[2] <= time:  # C25', 'r[2] < time:  # C25'),
    "C26": ('if time < self._s["clock"]:', 'if False:'),
    "C27": ('if r[3] == "active" and r[2] is not None and r[2] <= time:  # C25', 'if r[3] in ("active", "cancelled") and r[2] is not None and r[2] <= time:  # C25'),
    "C28": ('self._s = self._validate(snapshot)  # C21', 'self._s = self._validate(snapshot); self._s["clock"] = 0  # C21'),
    "C29": ('return self._atomic(run)  # C09', 'return run()  # C09'),
    "C30": ('ordered.sort(key=lambda e: (e.get("order", 0), e.get("key", "")))', 'ordered = list(ordered)'),
    "C31": ('self._s["history"][at][resource]  # C31', 'self._s["balances"][resource]  # C31'),
    "C32": ('self._s = self._validate(snapshot)  # C21', 'old = self._s; self._s = self._validate(snapshot); self._s["history"] = old["history"]; self._s["revision"] = old["revision"]  # C21'),
    "C33": ('if event_id in seen:', 'if event_id in seen and self._s["clock"] == 0:'),
    "C34": ('self._s = before  # C08', 'before["seen"].update(self._s["seen"]); self._s = before  # C08'),
    "C35": ('return self._atomic(run)  # C09', 'return run()  # C09'),
    "C36": ('self.batch([] if events is None else events)  # C22', 'self.batch([])  # C22'),
}


def reference_source(level):
    source = Path(__file__).with_name("ledger.py").read_text()
    tree = ast.parse(source)
    allowed = {n for threshold, n, _ in OPERATIONS if threshold <= level}
    klass = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    lines = source.splitlines(keepends=True)
    for n in reversed(klass.body):
        if isinstance(n, ast.FunctionDef) and not n.name.startswith("_") and n.name not in allowed:
            del lines[n.lineno - 1:n.end_lineno]
    return "".join(lines).replace("LEVEL = 16", f"LEVEL = {level}")


def completion_gaps(level):
    """Cumulative semantic sites, deduplicating clauses sharing a primitive."""
    source = reference_source(level)
    gaps = {}
    for ident in clause_ids(level):
        target = MUTATIONS[ident][0]
        if source.count(target) != 1:
            raise RuntimeError(f"nonunique completion site: {ident}")
        line = source[:source.index(target)].count("\n")
        gaps.setdefault(line, []).append(ident)
    return gaps


def skeleton_source(level):
    # The one resize supplies boilerplate/control flow, not the missing semantics.
    # Every cumulative clause remains graded, including shared interaction sites.
    source = reference_source(level)
    lines = source.splitlines(keepends=True)
    for index, ids in completion_gaps(level).items():
        line = lines[index]
        indent = line[:len(line) - len(line.lstrip())]
        hole = f'_missing({"/".join(ids)!r})'
        lines[index] = indent + (f"if {hole}:" if line.lstrip().startswith("if ") else hole) + "\n"
    # Do not burden early rungs with unrelated future private implementations.
    klass = next(n for n in ast.parse(source).body if isinstance(n, ast.ClassDef))
    thresholds = {"_event": 3, "_validate": 8, "_advance": 11}
    for node in reversed(klass.body):
        if isinstance(node, ast.FunctionDef) and level < thresholds.get(node.name, 1):
            del lines[node.lineno - 1:node.end_lineno]
    return "def _missing(clauses):\n    raise NotImplementedError(clauses)\n\n" + "".join(lines)


def api_signatures(level, full=False):
    """The cumulative API shown to submissions and enforced by the worker."""
    signatures = []
    for threshold, name, signature in OPERATIONS:
        if threshold > level:
            continue
        args = [arg for arg in signature.split(', ')
                if full or (not (arg.startswith('expires=') and level < 11)
                            and not (arg.startswith('expected=') and level < 6)
                            and not (arg.startswith('at=') and level < 14))]
        signatures.append((name, ', '.join(args)))
    return signatures


def contract(level):
    signatures = [f"- `{name}({signature})`" for name, signature in api_signatures(level)]
    heading = f"# C{level}: frozen {VERSION} contract\n\n" + "\n".join(signatures)
    rules = '\n'.join(text for threshold, text in CONTRACT_RULES if threshold <= level)
    return (heading + "\n\nComplete the marked _missing sites; supplied code may also be edited.\n\n" +
            "\n".join(f"- {ident}: {CLAUSES[int(ident[1:]) - 1]}" for ident in clause_ids(level)) + "\n\n" + rules + "\n")


CONTRACT_RULES = ((1, """All methods belong to Ledger(), constructor takes no arguments.
Inputs/results are JSON-shaped Python data; methods must not mutate arguments.
Names are nonempty strings. Integers exclude bool/float and are unbounded.
Reserved IDs are never reusable.
Examples on independent Ledgers: create('a',10)->10; reserve('a','r',3)->7;
release('r')->10. Reserve/release return the affected available balance.
Only listed cumulative clauses govern this task.
"""),
    (2, """Invalid input raises ValueError('invalid'); direct-call argument binding
TypeError is allowed for wrong arity. Rejected operations do not change state."""),
    (3, """Events: exactly required op (string), args (list), optional order (integer),
key (string). Metadata is ignored for sorting until ordering is introduced.
Unsupported event operations fail. Allowed events initially are create/reserve/release
and batch. Direct nested batch members are rejected unless nesting is introduced.
Batch returns the list of event results. Batch after create('a',10), containing
reserve('a','r',3),release('r'), returns [7,10]."""),
    (4, """Apply may wrap any supported event, including batch/apply, and returns the
wrapped result. Event identity uses type-sensitive JSON equality: true and 1 differ.
Failed IDs are not cached. Cached results are detached."""),
    (5, "Cancel is now an event and returns the affected available balance."),
    (6, """Versions start at 1. Successful create/reserve/finish increments the affected
resource once. Expected maps for reserve/release/cancel name that resource. Apply
expected may name any existing resources; cached retries ignore expected. Optional
expected defaults to None. After create/reserve/release, version('a') returns 3."""),
    (7, "Batch sorting is stable by (order, key); before this rung use input order."),
    (8, """Snapshot exact fields: balances {name: nonnegative int}, versions {same names:
positive int}, reservations {id: [existing resource, positive amount, expiry or
None, status]}, clock/revision nonnegative int, history list of balance maps
length revision+1, seen {nonempty ID: [event dictionary, JSON result]}. Status is
active/released/cancelled/expired. Until expiry is introduced, expiry is None.
history[0] is {}, history[-1] equals balances; history maps use only known resources
and nonnegative integers. Validation is structural, not proof of legal operations.
Successful create/reserve/finish increments revision once and appends a balances
copy. Empty batches, reads and cached retries never increment. Snapshots are detached.
Read operations are not events."""),
    (9, """Restore replaces all state, including versions/cache/history; failed replay
rolls back to before restore. Restore is not an event and returns the replay batch
result (or [] if absent)."""),
    (10, """Transfer is an event, returns [new_source_balance,new_target_balance], and
increments revision once globally, versions once each. Expected names both resources."""),
    (11, """No public advance method: advance(t) is an event returning t. Advance does
not increment revision. Expiry is a nonnegative integer and active expiry exceeds
clock. Optional expires defaults to None. Advancing the same time twice does not
duplicate expiry. Advance expires active reservations only and bumps affected
resource versions once each."""),
    (13, "Direct nested batch members are now allowed with stable sorting at every depth."),
    (14, """Optional at defaults to None. At C14 version('a',1)->10, version('a',2)->7
after create('a',10),reserve('a','r',3): historical BALANCE, not historical version."""),
)


WORKER = r'''import contextlib, copy, importlib.util, inspect, json, sys

def resolve(x, saved):
    if type(x) is dict:
        if set(x) == {"$ref"}:
            return saved[x["$ref"]]
        return {k: resolve(v, saved) for k, v in x.items()}
    if type(x) is list:
        return [resolve(v, saved) for v in x]
    return x

def execute(factory, fixtures, level, oracle=False):
    outcomes = {}
    for case in fixtures:
        obj, saved, trace = factory(), {}, []
        for op, raw, raw_kwargs in case["calls"]:
            args = resolve(copy.deepcopy(raw), saved)
            kwargs = resolve(copy.deepcopy(raw_kwargs), saved)
            before_args = copy.deepcopy([args, kwargs])
            try:
                if op == "$save":
                    saved[args[0]] = obj.run("snapshot", []) if oracle else obj.snapshot()
                    result = None
                elif op == "$mutate":
                    name, field, key, value = args
                    saved[name][field][key] = value
                    result = None
                else:
                    if oracle:
                        optional = {'reserve': ['expires', 'expected'],
                                    'release': ['expected'], 'cancel': ['expected'],
                                    'apply': ['expected'], 'transfer': ['expected'],
                                    'version': ['at'], 'snapshot': ['candidate'],
                                    'restore': ['events']}.get(op, [])
                        positional = list(args)
                        if kwargs:
                            positional += [kwargs.get(name) for name in optional]
                        result = obj.run(op, positional)
                    else:
                        result = getattr(obj, op)(*args, **kwargs)
                entry = {"ok": copy.deepcopy(result)}
            except Exception as exc:
                entry = {"error": type(exc).__name__, "message": str(exc)}
            if not op.startswith("$") and json.dumps([args, kwargs], sort_keys=True) != json.dumps(before_args, sort_keys=True):
                entry["argument_mutation"] = True
            if level >= 8:
                try:
                    entry["state"] = copy.deepcopy(obj.run("snapshot", []) if oracle else obj.snapshot())
                except Exception as exc:
                    entry["state_error"] = type(exc).__name__
            trace.append(entry)
        outcomes[case["id"]] = trace
    return outcomes

if __name__ == "__main__":
    path, level = sys.argv[1], int(sys.argv[2])
    request = json.load(sys.stdin)
    fixtures = request["fixtures"]
    with contextlib.redirect_stdout(sys.stderr):
        try:
            spec = importlib.util.spec_from_file_location("submission", path)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            factory = module.Ledger
            for name, signature in request["api"]:
                actual = list(inspect.signature(getattr(factory, name)).parameters.values())[1:]
                shape = lambda ps: [(p.name, p.kind, p.default) for p in ps]
                # The supplied full reference remains compatible, including reserve's
                # future expires slot before expected at C6-C10.
                for candidate in (signature, request["full_api"][name]):
                    namespace = {}
                    exec("def expected(self, " + candidate + "): pass", namespace)
                    wanted = list(inspect.signature(namespace["expected"]).parameters.values())[1:]
                    if (shape(wanted) == shape(actual[:len(wanted)]) and
                            all(p.default is not inspect.Parameter.empty for p in actual[len(wanted):])):
                        break
                else:
                    raise ValueError("API signature mismatch: " + name)
        except Exception as exc:
            result = {"submission_error": type(exc).__name__}
        else:
            try:
                result = {"outcomes": execute(factory, fixtures, level)}
                json.dumps(result, allow_nan=False)
            except Exception as exc:
                result = {"submission_error": type(exc).__name__}
    print(json.dumps(result, allow_nan=False))
'''


def expected_outcomes(level, fixtures, with_checks=False) -> Any:
    namespace: dict[str, Any] = {"__name__": "trusted_checker"}
    exec(WORKER, namespace)
    objects = []
    def factory():
        obj = Oracle(level)
        objects.append(obj)
        return obj
    outcomes = namespace["execute"](factory, fixtures, level, True)
    if with_checks:
        return outcomes, sum(o.invariant_checks for o in objects)
    return outcomes


def _worker(path, level, fixtures, worker, timeout) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        p = subprocess.run([sys.executable, "-I", "-S", str(worker), str(path), str(level)],
                           input=encoded(dict(fixtures=fixtures, api=api_signatures(level),
                                              full_api=dict(api_signatures(level, full=True)))),
                           capture_output=True, timeout=timeout,
                           cwd=worker.parent)
    except subprocess.TimeoutExpired as exc:
        return {"class": "model_failure", "reason": "checker_workload_timeout",
                "seconds": time.perf_counter() - start, "stdout": str(exc.stdout), "stderr": str(exc.stderr)}
    except OSError as exc:
        return {"class": "test_fault", "reason": "worker_launch: " + str(exc)}
    evidence = {"seconds": time.perf_counter() - start, "stdout": p.stdout.decode(errors="replace"),
                "stderr": p.stderr.decode(errors="replace"), "returncode": p.returncode}
    if p.returncode:
        return dict(evidence, **{"class": "test_fault", "reason": "grader_process_crash"})
    try:
        data = json.loads(p.stdout)
        if not isinstance(data, dict) or not ("outcomes" in data or "submission_error" in data):
            raise ValueError("bad worker envelope")
    except (ValueError, TypeError):
        return dict(evidence, **{"class": "test_fault", "reason": "grader_protocol"})
    return dict(evidence, data=data)


def grade(submission, level, bundle):
    """Trusted parent, fresh child; immutable fixtures/oracle come from bundle.

    Returns pass/model_failure/test_fault, never executes submission in parent.
    Runner must first isolate and copy only ledger.py; OS sandbox is its gate.
    """
    bundle, submission = Path(bundle), Path(submission)
    try:
        manifest = json.loads((bundle / "manifest.json").read_text())
        for name, sha in manifest["trusted_hashes"].items():
            if digest((bundle / name).read_bytes()) != sha:
                raise ValueError("trusted bundle changed: " + name)
        if digest(Path(__file__).read_bytes()) != manifest["checker_sha256"]:
            raise ValueError("checker changed")
        if digest(Path(__file__).with_name("ledger.py").read_bytes()) != manifest["reference_template_sha256"]:
            raise ValueError("reference changed")
        if manifest["level"] != level:
            raise ValueError("wrong level")
        if tree_hash(bundle / "start") != manifest["starting_sha256"]:
            raise ValueError("starting snapshot changed")
        fixtures = json.loads((bundle / "fixtures.json").read_text())
        expected = json.loads((bundle / "oracle.json").read_text())
        timeout = manifest["timeout_seconds"]
    except Exception as exc:
        return {"class": "test_fault", "reason": str(exc)}
    if not submission.is_file() or submission.is_symlink():
        return {"class": "model_failure", "reason": "missing_or_unsafe_submission"}
    result = _worker(submission.resolve(), level, fixtures, bundle / "worker.py", timeout)
    if "class" in result:
        return result
    data = result.pop("data")
    if "submission_error" in data:
        return dict(result, **{"class": "model_failure", "reason": data["submission_error"]})
    actual = data["outcomes"]
    if not isinstance(actual, dict):
        return dict(result, **{"class": "test_fault", "reason": "grader_outcomes_protocol"})
    def without_messages(value):
        if isinstance(value, dict):
            return {k: without_messages(v) for k, v in value.items() if k != "message"}
        if isinstance(value, list):
            return [without_messages(v) for v in value]
        return value

    failed = [k for k in expected
              if encoded(without_messages(actual.get(k))) != encoded(without_messages(expected[k]))]
    clause_results = {k: k not in failed for k in manifest["clauses"]}
    return dict(result, **{"class": "model_failure" if failed else "pass", "failed_tests": failed,
                           "clause_results": clause_results, "passed_clauses": sum(clause_results.values()),
                           "expected_sha256": digest(encoded(expected))})


def collect_submission(workspace, bundle, destination):
    """Verify protected inputs and copy only one regular ledger.py for grading.

    This is a collector, not an OS sandbox. The runner must isolate both actors.
    """
    workspace, bundle, destination = Path(workspace), Path(bundle), Path(destination)
    try:
        if workspace.is_symlink() or any(p.is_symlink() for p in workspace.rglob("*")):
            return {"class": "model_failure", "reason": "workspace_symlink"}
        for original in (bundle / "start").iterdir():
            if original.name == "ledger.py":
                continue
            target = workspace / original.name
            if not target.is_file() or target.read_bytes() != original.read_bytes():
                return {"class": "test_fault", "reason": "protected_input_changed:" + original.name}
        source = workspace / "ledger.py"
        if not source.is_file():
            return {"class": "model_failure", "reason": "missing_submission"}
        if destination.resolve() == workspace.resolve() or workspace.resolve() in destination.resolve().parents:
            return {"class": "test_fault", "reason": "collector_destination_inside_workspace"}
        destination.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(source, destination / "ledger.py", follow_symlinks=False)
        return {"class": "collected", "submission": str((destination / "ledger.py").resolve()),
                "sha256": digest((destination / "ledger.py").read_bytes())}
    except OSError as exc:
        return {"class": "test_fault", "reason": str(exc)}


# Public examples by the level that introduces the operation. Each level's file shows only
# the operations that level has, so no level's material shows later levels (sponsor ruling
# sponsor-ruling-coding-examples-20261130.md).
PUBLIC_EXAMPLES = [
    (3, ['self.assertEqual(x.batch([]), [])']),
    (4, ['e = {"op": "reserve", "args": ["a", "r", 2]}',
         'self.assertEqual(x.apply("id", e), 8)',
         'self.assertEqual(x.apply("id", e), 8)']),
    (5, ['self.assertEqual(x.cancel("r"), 10)']),
    (6, ['self.assertEqual(x.version("a"), 3)']),
    (8, ['s = x.snapshot()', 'self.assertEqual(x.snapshot(s), s)']),
    (9, ['self.assertEqual(x.restore(s), [])']),
    (10, ['x.create("b", 0)', 'self.assertEqual(x.transfer("a", "b", 2), [8, 2])']),
]


def public_tests(level):
    added = [line for start, lines in PUBLIC_EXAMPLES if level >= start for line in lines]
    body = """import unittest
from ledger import Ledger

class PublicTests(unittest.TestCase):
    def test_example(self):
        x = Ledger()
        self.assertEqual(x.create("a", 10), 10)
        self.assertEqual(x.reserve("a", "r", 3), 7)
        self.assertEqual(x.release("r"), 10)
"""
    if added:
        body += "\n    def test_added_operations(self):\n        x = Ledger()\n        x.create(\"a\", 10)\n"
        body += "".join(f"        {line}\n" for line in added)
    return body + "\nif __name__ == \"__main__\":\n    unittest.main()\n"


def tree_hash(path):
    return digest(encoded({str(p.relative_to(path)): digest(p.read_bytes())
                           for p in sorted(path.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}))


def generate(level, destination, seed=23017) -> dict[str, Any]:
    """Build unscored rung, exact starting snapshot, immutable oracle and checker."""
    clause_ids(level)
    root = Path(destination).resolve()
    repository = Path(__file__).resolve().parent.parent
    if root == repository or repository in root.parents:
        raise ValueError("validation artifacts must be outside the repository")
    root.mkdir(parents=True, exist_ok=False)
    start = root / "start"
    start.mkdir()
    (start / "ledger.py").write_text(skeleton_source(level))
    (start / "__init__.py").write_text("from .ledger import Ledger\n")
    (start / "test_public.py").write_text(public_tests(level))
    (start / "CONTRACT.md").write_text(contract(level))
    (start / "PROMPT.md").write_text(f"Implement the C{level} Ledger API in ledger.py. Read CONTRACT.md. "
        "Run test_public.py for examples; external hidden checks remain authoritative. "
        "Only ledger.py is a submission; do not alter protected inputs. Use Python stdlib only.\n")
    (start / "task.json").write_bytes(encoded(dict(version=VERSION, level=level, seed=seed,
        clauses=clause_ids(level), protected={n: digest((start / n).read_bytes())
        for n in ["__init__.py", "CONTRACT.md", "PROMPT.md", "test_public.py"]})))
    starting_hash = tree_hash(start)
    fixtures = scenarios(level, seed)
    expected, invariant_count = expected_outcomes(level, fixtures, with_checks=True)
    # Also independently revalidate every observable snapshot in expected traces.
    for trace in expected.values():
        for entry in trace:
            if "state" in entry:
                Oracle(level).validated(entry["state"])
                invariant_count += 1
    (root / "fixtures.json").write_bytes(encoded(fixtures))
    (root / "oracle.json").write_bytes(encoded(expected))
    (root / "worker.py").write_text(WORKER)
    reference = root / "reference"
    shutil.copytree(start, reference)
    source = reference_source(level)
    (reference / "ledger.py").write_text(source)
    samples = []
    for _ in range(3):
        sample = _worker(reference / "ledger.py", level, fixtures, root / "worker.py", 120)
        (root / f"calibration-{len(samples)}.json").write_bytes(encoded(sample))
        if "class" in sample or encoded(sample.get("data", {}).get("outcomes")) != encoded(expected):
            raise RuntimeError(f"C{level} reference/oracle calibration mismatch: {root}")
        samples.append(sample["seconds"])
    timeout = 20 * max(samples) + 5 * statistics.median(samples)
    manifest = dict(version=VERSION, level=level, seed=seed, purpose="unscored_build_validation",
                    operations=len([n for t, n, _ in OPERATIONS if t <= level]),
                    clauses=clause_ids(level), starting_sha256=starting_hash,
                    reference_sha256=digest(source.encode()), checker_sha256=digest(Path(__file__).read_bytes()),
                    reference_template_sha256=digest(Path(__file__).with_name("ledger.py").read_bytes()),
                    oracle_invariant_checks=invariant_count, calibration_seconds=samples,
                    test_ids=[s["id"] for s in fixtures],
                    tests_by_kind={k: sum(s["kind"] == k for s in fixtures) for k in ["clause", "boundary", "seeded"]},
                    timeout_seconds=timeout, timeout_formula="20*max+5*median of 3 reference checker workloads",
                    trusted_hashes={n: digest((root / n).read_bytes()) for n in ["fixtures.json", "oracle.json", "worker.py"]})
    (root / "manifest.json").write_bytes(encoded(manifest))
    (root / "reference-build.json").write_bytes(encoded(dict(from_start=starting_hash, replaced=["ledger.py"], result=tree_hash(reference))))
    return manifest


def validate(destination):
    root = Path(destination).resolve()
    repository = Path(__file__).resolve().parent.parent
    if root == repository or repository in root.parents:
        raise ValueError("validation artifacts must be outside the repository")
    root.mkdir(parents=True, exist_ok=False)
    summary: dict[str, Any] = dict(version=VERSION, purpose="build_checker_validation_only", levels=[], faults=[])
    for level in range(1, 17):
        bundle = root / f"C{level:02}"
        manifest = generate(level, bundle)
        record: dict[str, Any] = dict(level=level, operations=manifest["operations"], clauses=len(manifest["clauses"]), coverage=[])
        for label, code in [("empty", ""), ("malformed", "def broken(:\n")]:
            candidate = bundle / label
            shutil.copytree(bundle / "start", candidate)
            (candidate / "ledger.py").write_text(code)
        public = subprocess.run([sys.executable, "-I", "-S", "-c",
            "import sys,unittest;sys.path.insert(0,sys.argv[1]);import test_public;"
            "r=unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromModule(test_public));"
            "sys.exit(not r.wasSuccessful())", str(bundle / "reference")], capture_output=True,
            timeout=manifest["timeout_seconds"])
        (bundle / "public-test-result.json").write_bytes(encoded(dict(returncode=public.returncode,
            stdout=public.stdout.decode(errors="replace"), stderr=public.stderr.decode(errors="replace"))))
        record["public_tests"] = public.returncode == 0
        if public.returncode:
            summary["faults"].append(f"C{level}:public-tests")
        for name, path in [("reference", bundle / "reference/ledger.py"), ("untouched", bundle / "start/ledger.py"),
                           ("missing", bundle / "missing.py"), ("empty", bundle / "empty/ledger.py"),
                           ("malformed", bundle / "malformed/ledger.py")]:
            outcome = grade(path, level, bundle)
            (bundle / (name + "-result.json")).write_bytes(encoded(outcome))
            record[name] = outcome["class"]
            if outcome["class"] != ("pass" if name == "reference" else "model_failure"):
                summary["faults"].append(f"C{level}:{name}")
        for ident in manifest["clauses"]:
            candidate = bundle / "mutants" / ident
            shutil.copytree(bundle / "start", candidate)
            source = (bundle / "reference/ledger.py").read_text()
            old, new = MUTATIONS[ident]
            if source.count(old) != 1:
                raise RuntimeError(f"mutation {ident} not unique in C{level}")
            (candidate / "ledger.py").write_text(source.replace(old, new))
            outcome = grade(candidate / "ledger.py", level, bundle)
            (candidate / "result.json").write_bytes(encoded(outcome))
            binding = dict(clause=ident, test=ident, mutant=str(candidate / "ledger.py"),
                           starting_sha256=manifest["starting_sha256"],
                           mutant_sha256=digest((candidate / "ledger.py").read_bytes()),
                           edit={"old": old, "new": new}, outcome=outcome["class"],
                           detected_by=outcome.get("failed_tests", []))
            record["coverage"].append(binding)
            if outcome["class"] != "model_failure" or ident not in binding["detected_by"]:
                summary["faults"].append(f"C{level}:{ident}:not-rejected-by-target")
        summary["levels"].append(record)
        (root / "validation.json").write_bytes(encoded(summary))
    summary["fault_injections"] = []
    for label, code in [("crash", "raise RuntimeError('injected grader crash')\n"),
                        ("protocol", "print('not-json')\n"), ("corrupt-fixture", None)]:
        probe = root / ("fault-" + label)
        shutil.copytree(root / "C01", probe)
        if code is not None:
            (probe / "worker.py").write_text(code)
            manifest = json.loads((probe / "manifest.json").read_text())
            manifest["trusted_hashes"]["worker.py"] = digest(code.encode())
            (probe / "manifest.json").write_bytes(encoded(manifest))
        else:
            (probe / "fixtures.json").write_text("[]")
        outcome = grade(probe / "reference/ledger.py", 1, probe)
        (probe / "injection-result.json").write_bytes(encoded(outcome))
        summary["fault_injections"].append(dict(probe=label, outcome=outcome["class"]))
        if outcome["class"] != "test_fault":
            summary["faults"].append("fault-injection:" + label)
    summary["passed"] = not summary["faults"]
    summary["mutants"] = sum(len(r["coverage"]) for r in summary["levels"])
    (root / "validation.json").write_bytes(encoded(summary))
    (root / "hashes.json").write_bytes(encoded({str(p.relative_to(root)): digest(p.read_bytes())
        for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.name != "hashes.json"}))
    return summary


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument("--validate", type=Path, required=True)
    args = parser.parse_args()
    preexisting = args.validate.exists()
    try:
        result = validate(args.validate)
    except Exception as exc:
        import traceback
        root = args.validate.resolve()
        repository = Path(__file__).resolve().parent.parent
        if not preexisting and root.is_dir() and root != repository and repository not in root.parents:
            (root / "build-fault.txt").write_text(traceback.format_exc())
        print(json.dumps({"passed": False, "class": "test_fault", "reason": str(exc), "path": str(root)}, sort_keys=True))
        return 1
    output = json.dumps({"passed": result["passed"], "levels": len(result["levels"]),
                         "mutants": result["mutants"], "faults": result["faults"], "path": str(args.validate)}, sort_keys=True)
    (args.validate / "command-output.txt").write_text(output + "\n")
    hashes = json.loads((args.validate / "hashes.json").read_text())
    hashes["command-output.txt"] = digest((output + "\n").encode())
    (args.validate / "hashes.json").write_bytes(encoded(hashes))
    print(output)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
