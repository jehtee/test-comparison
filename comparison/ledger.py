"""Trusted synthetic ledger reference; copied (never imported) into C fixtures."""
from copy import deepcopy
from json import dumps

LEVEL = 16


class Ledger:
    def __init__(self):
        self._s = {"balances": {}, "reservations": {}, "versions": {},
                   "clock": 0, "revision": 0, "history": [{}], "seen": {}}

    def _integer(self, x):
        if type(x) is not int:  # C07
            raise ValueError("invalid")

    def _name(self, x):
        if type(x) is not str or not x:
            raise ValueError("invalid")

    def _account(self, name):
        self._name(name)
        if name not in self._s["balances"]:
            raise ValueError("invalid")

    def _expected(self, names, expected):
        if expected is not None:
            if LEVEL < 6 or type(expected) is not dict or set(expected) != set(names):
                raise ValueError("invalid")
            for n in names:
                self._account(n)
                self._integer(expected[n])
                if expected[n] != self._s["versions"][n]:  # C16
                    raise ValueError("invalid")

    def _touch(self, names):
        for n in names:
            self._s["versions"][n] += 1  # C15
        self._s["revision"] += 1
        self._s["history"].append(deepcopy(self._s["balances"]))

    def _atomic(self, action):
        before = deepcopy(self._s)
        try:
            return action()
        except ValueError:
            self._s = before  # C08
            raise

    def create(self, resource, capacity):
        def run():
            self._name(resource)
            self._integer(capacity)
            if capacity < 0 or resource in self._s["balances"]:  # C01
                raise ValueError("invalid")
            self._s["balances"][resource] = capacity  # C06
            self._s["versions"][resource] = 0
            self._touch([resource])
            return capacity
        return self._atomic(run)

    def reserve(self, resource, reservation, amount, expires=None, expected=None):
        def run():
            self._account(resource)
            self._name(reservation)
            self._integer(amount)
            if reservation in self._s["reservations"]:  # C05
                raise ValueError("invalid")
            if amount <= 0 or amount > self._s["balances"][resource]:  # C04
                raise ValueError("invalid")
            self._expected([resource], expected)
            if expires is not None:
                self._integer(expires)
                if LEVEL < 11 or expires <= self._s["clock"]:
                    raise ValueError("invalid")
            self._s["balances"][resource] -= amount  # C02
            self._s["reservations"][reservation] = [resource, amount, expires, "active"]
            self._touch([resource])
            return self._s["balances"][resource]
        return self._atomic(run)

    def _finish(self, reservation, status, expected=None):
        self._name(reservation)
        r = self._s["reservations"].get(reservation)
        if r is None or r[3] != "active":  # C14
            raise ValueError("invalid")
        self._expected([r[0]], expected)
        self._s["balances"][r[0]] += r[1]  # C03
        r[3] = status
        self._touch([r[0]])
        return self._s["balances"][r[0]]

    def release(self, reservation, expected=None):
        return self._atomic(lambda: self._finish(reservation, "released", expected))

    def cancel(self, reservation, expected=None):
        return self._atomic(lambda: self._finish(reservation, "cancelled", expected))  # C13

    def version(self, resource, at=None):
        self._account(resource)
        if at is None:
            return self._s["versions"][resource]
        self._integer(at)
        if LEVEL < 14 or not 0 <= at <= self._s["revision"]:
            raise ValueError("invalid")
        if resource not in self._s["history"][at]:
            raise ValueError("invalid")
        return self._s["history"][at][resource]  # C31

    def _event(self, event):
        if type(event) is not dict or not {"op", "args"} <= set(event):
            raise ValueError("invalid")
        if set(event) - {"op", "args", "order", "key"} or type(event["args"]) is not list:
            raise ValueError("invalid")
        self._integer(event.get("order", 0))
        if type(event.get("key", "")) is not str:
            raise ValueError("invalid")
        op = event["op"]
        allowed = {"create", "reserve", "release"}
        for threshold, name in [(3, "batch"), (4, "apply"), (5, "cancel"), (10, "transfer"), (11, "advance")]:
            if LEVEL >= threshold:
                allowed.add(name)
        if type(op) is not str or op not in allowed:
            raise ValueError("invalid")
        try:
            return self._advance(*event["args"]) if op == "advance" else getattr(self, op)(*event["args"])
        except TypeError:
            raise ValueError("invalid") from None

    def batch(self, events):
        def run():
            if type(events) is not list:
                raise ValueError("invalid")
            ordered = list(events)
            if LEVEL >= 7:
                for e in ordered:
                    if type(e) is not dict:
                        raise ValueError("invalid")
                    self._integer(e.get("order", 0))
                    if type(e.get("key", "")) is not str:
                        raise ValueError("invalid")
                ordered.sort(key=lambda e: (e.get("order", 0), e.get("key", "")))  # C17
            if LEVEL < 13 and any(e.get("op") == "batch" for e in ordered if type(e) is dict):
                raise ValueError("invalid")
            results = [self._event(e) for e in ordered]  # C18
            return results  # C10
        return self._atomic(run)  # C09

    def apply(self, event_id, event, expected=None):
        def run():
            self._name(event_id)
            seen = self._s["seen"]
            if event_id in seen:
                if dumps(seen[event_id][0], sort_keys=True) != dumps(event, sort_keys=True):  # C12
                    raise ValueError("invalid")
                return deepcopy(seen[event_id][1])  # C11
            if expected is not None:
                if type(expected) is not dict:
                    raise ValueError("invalid")
                self._expected(list(expected), expected)
            result = self._event(event)
            seen[event_id] = [deepcopy(event), deepcopy(result)]
            return result
        return self._atomic(run)

    def snapshot(self, candidate=None):
        if candidate is None:
            return deepcopy(self._s)  # C19
        return self._validate(candidate)  # C20

    def _validate(self, candidate):
        # A snapshot is a portable, fully validated state, not executable data.
        try:
            c = deepcopy(candidate)
            if type(c) is not dict or set(c) != set(self._s):
                raise ValueError("invalid")
            for field in ("balances", "reservations", "versions", "seen"):
                if type(c[field]) is not dict:
                    raise ValueError("invalid")
            for field in ("clock", "revision"):
                self._integer(c[field])
                if c[field] < 0:
                    raise ValueError("invalid")
            if set(c["balances"]) != set(c["versions"]):
                raise ValueError("invalid")
            for name, balance in c["balances"].items():
                self._name(name)
                self._integer(balance)
                self._integer(c["versions"][name])
                if balance < 0 or c["versions"][name] < 1:
                    raise ValueError("invalid")
            for name, r in c["reservations"].items():
                self._name(name)
                if type(r) is not list or len(r) != 4 or r[0] not in c["balances"]:
                    raise ValueError("invalid")
                self._integer(r[1])
                if r[1] <= 0 or r[3] not in ("active", "released", "cancelled", "expired"):
                    raise ValueError("invalid")
                if r[2] is not None:
                    self._integer(r[2])
                    if LEVEL < 11 or r[2] < 0 or (r[3] == "active" and r[2] <= c["clock"]):
                        raise ValueError("invalid")
            if type(c["history"]) is not list or len(c["history"]) != c["revision"] + 1:
                raise ValueError("invalid")
            if c["history"][0] != {} or c["history"][-1] != c["balances"]:
                raise ValueError("invalid")
            for h in c["history"]:
                if type(h) is not dict or not set(h) <= set(c["balances"]):
                    raise ValueError("invalid")
                for n, v in h.items():
                    self._name(n)
                    self._integer(v)
                    if v < 0:
                        raise ValueError("invalid")
            for name, pair in c["seen"].items():
                self._name(name)
                if type(pair) is not list or len(pair) != 2 or type(pair[0]) is not dict:
                    raise ValueError("invalid")
            return c
        except (KeyError, TypeError, IndexError):
            raise ValueError("invalid") from None

    def restore(self, snapshot, events=None):
        def run():
            self._s = self._validate(snapshot)  # C21
            return self.batch([] if events is None else events)  # C22
        return self._atomic(run)

    def transfer(self, source, target, amount, expected=None):
        def run():
            self._account(source)
            self._account(target)
            self._integer(amount)
            if source == target or amount <= 0 or amount > self._s["balances"][source]:
                raise ValueError("invalid")
            self._expected([source, target], expected)
            self._s["balances"][source] -= amount  # C23
            self._s["balances"][target] += amount
            self._touch([source, target])  # C24
            return [self._s["balances"][source], self._s["balances"][target]]
        return self._atomic(run)

    def _advance(self, time):
        self._integer(time)
        if time < self._s["clock"]:  # C26
            raise ValueError("invalid")
        self._s["clock"] = time
        for name, r in sorted(self._s["reservations"].items()):
            if r[3] == "active" and r[2] is not None and r[2] <= time:  # C25
                self._finish(name, "expired")
        return time
