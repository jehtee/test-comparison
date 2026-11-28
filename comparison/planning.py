"""Synthetic planning family: trusted data-only checker and build validation.

No model, solver, tuning, pilot, or scored invocation is performed here.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
from pathlib import Path
import random
import shutil
import sys

VERSION = "planning-v1"
# Each tuple freezes jobs, workers, slots, prerequisite edges, optional jobs,
# exclusions, window slack, deadline slack, budget slack, resource capacity.
LADDER = (
    (4, 2, 12, 2, 0, 0, 4, 5, 12, 2),
    (6, 2, 16, 5, 0, 0, 4, 5, 12, 2),
    (8, 3, 20, 7, 0, 0, 4, 5, 12, 2),
    (10, 3, 24, 9, 0, 0, 4, 5, 12, 2),
    (12, 3, 28, 12, 0, 0, 4, 5, 12, 2),
    (14, 3, 32, 15, 0, 0, 4, 4, 12, 2),
    (16, 4, 36, 18, 2, 0, 4, 4, 12, 2),
    (18, 4, 40, 21, 4, 1, 4, 4, 12, 2),
    (20, 4, 44, 25, 4, 1, 4, 4, 10, 2),
    (22, 4, 48, 30, 4, 1, 3, 4, 10, 1),
    (24, 4, 52, 42, 4, 1, 3, 4, 10, 1),
    (25, 4, 56, 44, 6, 3, 3, 4, 10, 1),
    (26, 4, 60, 48, 6, 3, 2, 3, 6, 1),
    (28, 4, 64, 62, 8, 5, 2, 3, 6, 1),
    (30, 4, 68, 72, 8, 6, 1, 2, 3, 1),
    (32, 4, 72, 90, 8, 8, 1, 1, 1, 1),
)
BASE_CLAUSES = ("schema", "job_set", "duration", "eligibility", "precedence",
                "bounds", "worker_overlap", "ordering", "trace")
ADDITIONS = {3: "availability", 4: "resource", 5: "release",
             6: "deadline", 7: "selection", 8: "exclusion", 9: "cost"}


def clauses(level):
    return list(BASE_CLAUSES) + [v for k, v in ADDITIONS.items() if level >= k]


def encoded(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _keys(value, keys):
    return type(value) is dict and set(value) == set(keys.split())


def _integer(value):
    return type(value) is int


def _pairs(items):
    return itertools.combinations(items, 2)


def requirements(f):
    """Public trace bindings: each constraint names its exact assignment IDs."""
    jobs = f["jobs"]
    out = []
    for clause in clauses(f["level"]):
        if clause in ("schema", "ordering", "trace"):
            out.append({"id": clause, "clause": clause, "jobs": [j["id"] for j in jobs]})
        elif clause == "precedence":
            out += [{"id": f"precedence:{p}:{j['id']}", "clause": clause,
                     "jobs": [p, j["id"]]} for j in jobs for p in j["prerequisites"]]
        elif clause == "exclusion":
            out += [{"id": f"exclusion:{i}", "clause": clause, "jobs": pair}
                    for i, pair in enumerate(f["exclusions"])]
        elif clause in ("job_set", "selection", "cost", "resource", "worker_overlap"):
            out.append({"id": clause, "clause": clause, "jobs": [j["id"] for j in jobs]})
        else:
            out += [{"id": f"{clause}:{j['id']}", "clause": clause, "jobs": [j["id"]]}
                    for j in jobs]
    return out


def add_trace(f, assignments):
    assignments = sorted(assignments, key=lambda a: (a["start"], a["job"]))
    chosen = {a["job"] for a in assignments}
    return {"assignments": assignments, "trace": [
        {"requirement": r["id"], "jobs": sorted(chosen.intersection(r["jobs"]))}
        for r in f["requirements"]]}


def generate(level, seed=1701):
    """Construct an unscored, seeded build fixture and two feasible witnesses."""
    if type(level) is not int or not 1 <= level <= 16 or type(seed) is not int:
        raise ValueError("integer level 1..16 and integer seed required")
    n, nw, horizon, edges, optional, nx, ws, ds, bs, cap = LADDER[level - 1]
    rng = random.Random(f"{VERSION}:{level}:{seed}")
    ids = [f"J{i:02}" for i in range(n)]
    workers = [{"id": f"W{i}", "windows": [[0, horizon]], "rate": 100 ** i}
               for i in range(nw)]
    jobs = []
    for i, jid in enumerate(ids):
        start = 2 * i
        wid = rng.randrange(nw)
        duration = 1 + rng.randrange(2)
        jobs.append({"id": jid, "duration": duration, "eligible": [f"W{wid}"],
                     "prerequisites": [], "required": i < n - optional,
                     "windows": [[max(0, start - ws), start + duration + ws]],
                     "release": max(0, start - ws),
                     "deadline": start + duration + ds,
                     "resource": 1, "fee": 1 + rng.randrange(4)})
    jobs[0].update(duration=2, eligible=["W0"])
    jobs[1].update(duration=2, eligible=["W0", "W1"])
    for i in (0, 1):
        jobs[i]["windows"] = [[max(0, 2 * i - ws), 2 * i + 2 + ws]]
        jobs[i]["deadline"] = 2 * i + 2 + ds
    candidates = [(p, j) for j in range(1, n) for p in range(min(j, n - optional))]
    # Adjacent links guarantee a nontrivial chain; the remaining edges are seeded.
    chain = [(i - 1, i) for i in range(1, n - optional)]
    rng.shuffle(candidates)
    chosen_edges = list(dict.fromkeys(chain + candidates))[:edges]
    for p, j in chosen_edges:
        jobs[j]["prerequisites"].append(ids[p])
    for job in jobs:
        job["prerequisites"].sort()
    pairs = [ids[i:i + 2] for i in range(n - optional, n, 2)]
    table = [list(row) for row in itertools.product(*pairs)] if pairs else [[]]
    exclusions = [[pairs[i][1], pairs[j][0]] for i in range(len(pairs))
                  for j in range(len(pairs)) if i != j][:nx]
    selected = set(ids[:n - optional] + [p[0] for p in pairs])
    assignments = [{"job": j["id"], "worker": j["eligible"][0], "start": 2 * i,
                    "end": 2 * i + j["duration"]}
                   for i, j in enumerate(jobs) if j["id"] in selected]
    cost = sum(jobs[ids.index(a["job"])]["fee"] +
               (a["end"] - a["start"]) * workers[int(a["worker"][1:])]["rate"]
               for a in assignments)
    f = {"version": VERSION, "purpose": "build-validation", "level": level,
         "seed": seed, "horizon": horizon, "workers": workers, "jobs": jobs,
         "selection_table": table, "exclusions": exclusions,
         "capacity": cap, "budget": cost + bs,
         "policy": dict(zip(("jobs", "workers", "slots", "edges", "optional",
                             "exclusions", "window_slack", "deadline_slack",
                             "budget_slack", "capacity"), LADDER[level - 1]))}
    f["requirements"] = requirements(f)
    witness = add_trace(f, assignments)
    alternate = copy.deepcopy(assignments)
    for a in alternate:
        a["start"] += 1
        a["end"] += 1
    return f, witness, add_trace(f, alternate)


def _submission_schema(plan):
    if not _keys(plan, "assignments trace"):
        return False
    if type(plan["assignments"]) is not list or type(plan["trace"]) is not list:
        return False
    for a in plan["assignments"]:
        if not _keys(a, "job worker start end"):
            return False
        if type(a["job"]) is not str or type(a["worker"]) is not str:
            return False
        if not _integer(a["start"]) or not _integer(a["end"]):
            return False
    for r in plan["trace"]:
        if not _keys(r, "requirement jobs") or type(r["requirement"]) is not str:
            return False
        if type(r["jobs"]) is not list or any(type(j) is not str for j in r["jobs"]):
            return False
    return True


def check(f, plan):
    """Trusted checker; fixture corruption/programming faults must propagate."""
    if not _submission_schema(plan):
        return ["schema"]
    bad = set()
    level = f["level"]
    jobs = {j["id"]: j for j in f["jobs"]}
    workers = {w["id"]: w for w in f["workers"]}
    aa = plan["assignments"]
    chosen = {a["job"] for a in aa}
    required = {j["id"] for j in f["jobs"] if j["required"]}
    if len(chosen) != len(aa) or not required <= chosen or not chosen <= jobs.keys():
        bad.add("job_set")
    if aa != sorted(aa, key=lambda a: (a["start"], a["job"])):
        bad.add("ordering")
    by_job = {a["job"]: a for a in aa}
    for a in aa:
        if a["job"] not in jobs:
            continue
        j = jobs[a["job"]]
        s, e = a["start"], a["end"]
        if e - s != j["duration"]:
            bad.add("duration")
        if a["worker"] not in j["eligible"]:
            bad.add("eligibility")
        if not 0 <= s < e <= f["horizon"]:
            bad.add("bounds")
        if any(p not in by_job or by_job[p]["end"] > s for p in j["prerequisites"]):
            bad.add("precedence")
        if level >= 3 and (not any(lo <= s and e <= hi for lo, hi in j["windows"])
                           or a["worker"] not in workers
                           or not any(lo <= s and e <= hi
                                      for lo, hi in workers[a["worker"]]["windows"])):
            bad.add("availability")
        if level >= 5 and s < j["release"]:
            bad.add("release")
        if level >= 6 and e > j["deadline"]:
            bad.add("deadline")
    for a, b in _pairs(aa):
        if a["worker"] == b["worker"] and max(a["start"], b["start"]) < min(a["end"], b["end"]):
            bad.add("worker_overlap")
    if level >= 4:
        for t in range(f["horizon"]):
            if sum(jobs[a["job"]]["resource"] for a in aa
                   if a["job"] in jobs and a["start"] <= t < a["end"]) > f["capacity"]:
                bad.add("resource")
    if level >= 7 and sorted(chosen - required) not in [sorted(row) for row in f["selection_table"]]:
        bad.add("selection")
    if level >= 8 and any(set(pair) <= chosen for pair in f["exclusions"]):
        bad.add("exclusion")
    if level >= 9:
        cost = sum(jobs[a["job"]]["fee"] + jobs[a["job"]]["duration"] * workers[a["worker"]]["rate"]
                   for a in aa if a["job"] in jobs and a["worker"] in workers)
        if cost > f["budget"]:
            bad.add("cost")
    if plan["trace"] != add_trace(f, aa)["trace"]:
        bad.add("trace")
    return sorted(bad)


def independent_validate(f, plan):
    """Independent event-sweep oracle; no checker/schema/trace helper calls."""
    if type(plan) is not dict or sorted(plan) != ["assignments", "trace"]:
        return ["schema"]
    if type(plan["assignments"]) is not list or type(plan["trace"]) is not list:
        return ["schema"]
    for a in plan["assignments"]:
        if type(a) is not dict or sorted(a) != ["end", "job", "start", "worker"]:
            return ["schema"]
        if type(a["job"]) is not str or type(a["worker"]) is not str:
            return ["schema"]
        if type(a["start"]) is not int or type(a["end"]) is not int:
            return ["schema"]
    for r in plan["trace"]:
        if type(r) is not dict or sorted(r) != ["jobs", "requirement"]:
            return ["schema"]
        if type(r["requirement"]) is not str or type(r["jobs"]) is not list:
            return ["schema"]
        if any(type(x) is not str for x in r["jobs"]):
            return ["schema"]
    failures = []
    active = clauses(f["level"])
    entries = plan["assignments"]
    names = [a["job"] for a in entries]
    known = [j["id"] for j in f["jobs"]]
    mandatory = [j["id"] for j in f["jobs"] if j["required"]]
    if len(set(names)) != len(names) or any(x not in names for x in mandatory) or any(x not in known for x in names):
        failures.append("job_set")
    if [(a["start"], a["job"]) for a in entries] != sorted((a["start"], a["job"]) for a in entries):
        failures.append("ordering")
    price = 0
    events = []
    for a in entries:
        matching = [j for j in f["jobs"] if j["id"] == a["job"]]
        if not matching:
            continue
        j = matching[0]
        s, e = a["start"], a["end"]
        if e != s + j["duration"]:
            failures.append("duration")
        if a["worker"] not in j["eligible"]:
            failures.append("eligibility")
        if s < 0 or e <= s or e > f["horizon"]:
            failures.append("bounds")
        for parent in j["prerequisites"]:
            times = [x["end"] for x in entries if x["job"] == parent]
            if not times or times[-1] > s:
                failures.append("precedence")
        ws = [w for w in f["workers"] if w["id"] == a["worker"]]
        fits_job = sum(1 for lo, hi in j["windows"] if s >= lo and e <= hi)
        fits_worker = ws and any(s >= lo and e <= hi for lo, hi in ws[0]["windows"])
        if "availability" in active and not (fits_job and fits_worker):
            failures.append("availability")
        if "release" in active and s < j["release"]:
            failures.append("release")
        if "deadline" in active and e > j["deadline"]:
            failures.append("deadline")
        if ws:
            price += j["fee"] + j["duration"] * ws[0]["rate"]
        if max(s, 0) < min(e, f["horizon"]):
            events += [(max(s, 0), j["resource"]), (min(e, f["horizon"]), -j["resource"])]
    for i in range(len(entries)):
        for k in range(i):
            a, b = entries[i], entries[k]
            if (a["start"] < a["end"] and b["start"] < b["end"]
                    and a["worker"] == b["worker"] and a["start"] < b["end"] and b["start"] < a["end"]):
                failures.append("worker_overlap")
    occupancy = 0
    for time, delta in sorted(events):
        occupancy += delta
        if "resource" in active and occupancy > f["capacity"]:
            failures.append("resource")
    optional = set(names).difference(mandatory)
    if "selection" in active and not any(optional == set(row) for row in f["selection_table"]):
        failures.append("selection")
    if "exclusion" in active:
        for left, right in f["exclusions"]:
            if left in names and right in names:
                failures.append("exclusion")
    if "cost" in active and price > f["budget"]:
        failures.append("cost")
    expected = [{"requirement": r["id"], "jobs": sorted(set(names).intersection(r["jobs"]))}
                for r in f["requirements"]]
    if plan["trace"] != expected:
        failures.append("trace")
    return sorted(set(failures))


def audit_fixture(f):
    """Frozen facts are protected input, never a submitted schema."""
    if type(f) is not dict or type(f.get("level")) is not int or type(f.get("seed")) is not int:
        raise ValueError("invalid trusted fixture")
    expected, witness, alternate = generate(f["level"], f["seed"])
    if encoded(f) != encoded(expected):
        raise ValueError("fixture differs from frozen generator snapshot")
    for plan in (witness, alternate):
        errors = independent_validate(f, plan)
        if errors:
            raise ValueError(f"independent witness validation: {errors}")


def strict_load(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result
    def invalid(value):
        raise ValueError(f"non-finite number: {value}")
    return json.loads(data, object_pairs_hook=unique, parse_constant=invalid)


def evaluate(f, path, checker=check):
    """Malformed/missing output is not a corrupt fixture or grader crash."""
    try:
        audit_fixture(f)
        try:
            plan = strict_load(Path(path).read_bytes())
        except FileNotFoundError:
            return {"status": "model_failure", "violations": ["missing"]}
        except (ValueError, UnicodeError, RecursionError):
            return {"status": "model_failure", "violations": ["schema"]}
        errors = checker(f, plan)
        return {"status": "model_failure" if errors else "pass", "violations": errors}
    except Exception as exc:
        return {"status": "test_fault", "violations": [], "error": f"{type(exc).__name__}: {exc}"}


def mutants(f, witness):
    """Clause-targeting negative plans, built only from this exact witness."""
    out = {}
    for clause in clauses(f["level"]):
        plan = copy.deepcopy(witness)
        aa = plan["assignments"]
        if clause == "schema":
            plan["extra"] = "forbidden"
        elif clause == "job_set":
            aa.pop(0)
        elif clause == "duration":
            aa[0]["end"] += 1
        elif clause == "eligibility":
            aa[0]["worker"] = "W1"
        elif clause == "precedence":
            aa[1].update(start=0, end=2)
        elif clause == "bounds":
            aa[0].update(start=-2, end=0)
        elif clause == "worker_overlap":
            aa[1].update(start=1, end=3)
        elif clause == "ordering":
            aa.reverse()
        elif clause == "trace":
            plan["trace"].pop()
        elif clause == "availability":
            aa[0].update(start=f["horizon"] - 2, end=f["horizon"])
        elif clause == "resource":
            for a in aa[:f["capacity"] + 1]:
                duration = a["end"] - a["start"]
                a.update(start=0, end=duration)
        elif clause == "release":
            a = aa[-1]
            duration = a["end"] - a["start"]
            a.update(start=0, end=duration)
        elif clause == "deadline":
            end = f["jobs"][0]["deadline"] + 1
            aa[0].update(start=end - 2, end=end)
        elif clause == "selection":
            chosen = {a["job"] for a in aa}
            i, j = next((i, j) for i, j in enumerate(f["jobs"]) if j["id"] not in chosen)
            aa.append({"job": j["id"], "worker": j["eligible"][0], "start": 2 * i,
                       "end": 2 * i + j["duration"]})
        elif clause == "exclusion":
            left, right = f["exclusions"][0]
            required = {j["id"] for j in f["jobs"] if j["required"]}
            row = next(row for row in f["selection_table"] if left in row and right in row)
            chosen = required.union(row)
            aa[:] = [{"job": j["id"], "worker": j["eligible"][0], "start": 2 * i,
                      "end": 2 * i + j["duration"]}
                     for i, j in enumerate(f["jobs"]) if j["id"] in chosen]
        elif clause == "cost":
            aa[1]["worker"] = "W1"
        if clause not in ("schema", "ordering", "trace"):
            plan = add_trace(f, aa)
        out[clause] = plan
    out["empty"] = {"assignments": [], "trace": []}
    out["incomplete"] = {"assignments": witness["assignments"]}
    out["null"] = None
    return out


def prompt(f):
    active = ", ".join(clauses(f["level"]))
    return ("# Synthetic workflow planning\n\n"
            "Read facts.json and CONTRACT.md. Write only plan.json as declarative JSON.\n"
            "No shell, interpreter, solver, network, executable files, or code output.\n"
            "All jobs, organizations, and identifiers are synthetic.\n"
            f"Level P{f['level']}; active graded clauses: {active}.\n"
            "The policy object states frozen counts and slack, not extra constraints.\n"
            "Inactive features in facts are ignored. All active constraints are cumulative.\n"
            "Find any feasible plan; no optimization or exact witness matching.\n"
            "A trace entry must map every public requirement ID to exactly the assigned\n"
            "job IDs among its jobs, sorted. Preserve requirement list order.\n")


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return digest(data)


def validate(root):
    """Retain snapshots, independent cross-checks, mutants and hashes externally."""
    root = Path(root).expanduser().resolve()
    repo = Path(__file__).resolve().parents[1]
    if root == repo or repo in root.parents:
        raise ValueError("validation artifacts must be outside the repository")
    if root.exists() and any(root.iterdir()):
        raise ValueError("validation destination must be absent or empty")
    root.mkdir(parents=True, exist_ok=True)
    source_paths = [Path(__file__), repo / "tests/test_planning.py", repo / "PLANNING.md"]
    sources = {str(p.relative_to(repo)): digest(p.read_bytes()) for p in source_paths}
    report = {"version": VERSION, "purpose": "build-check-validation-only",
              "artifact_root": str(root), "sources": sources, "levels": [], "ok": True}
    for level in range(1, 17):
        f, witness, alternate = generate(level)
        audit_fixture(f)
        base = root / f"P{level:02}"
        hashes = {}
        def save(name, data):
            hashes[name] = _save(base / name, data)
        save("snapshot/facts.json", encoded(f))
        save("snapshot/prompt.md", prompt(f).encode())
        # Never expose generator recipes or validation witnesses in subject inputs.
        contract = (repo / "PLANNING.md").read_text()
        public = "# Synthetic workflow contract\n\n" + contract.split("## Facts and schemas\n", 1)[1].split("## Trusted API and retained validation\n", 1)[0]
        save("snapshot/CONTRACT.md", public.encode())
        snapshot_hash = digest(encoded({k: v for k, v in hashes.items() if k.startswith("snapshot/")}))
        # Construct each answer against the actual serialized, read-back starting facts.
        f = strict_load((base / "snapshot/facts.json").read_bytes())
        regenerated, witness, alternate = generate(f["level"], f["seed"])
        if encoded(regenerated) != encoded(f):
            raise ValueError("snapshot readback differs from construction input")
        def clone(name):
            shutil.copytree(base / "snapshot", base / "trusted" / name)
            for source in (base / "snapshot").iterdir():
                relative = f"trusted/{name}/{source.name}"
                sha = digest((base / relative).read_bytes())
                if sha != hashes[f"snapshot/{source.name}"]:
                    raise ValueError("case did not start from the exact snapshot")
                hashes[relative] = sha
        results, cross, coverage = {}, {}, {}
        cases = {"reference": witness, "alternate": alternate, **mutants(f, witness)}
        for name, plan in cases.items():
            clone(name)
            relative = f"trusted/{name}/plan.json"
            save(relative, encoded(plan))
            results[name] = evaluate(f, base / relative)
            direct = check(f, plan)
            oracle = independent_validate(f, plan)
            cross[name] = {"checker": direct, "independent": oracle, "agree": direct == oracle}
            if name in clauses(level):
                coverage[name] = {"test": "test_planning.PlanningTests.test_clause_mutants",
                                  "mutant": relative, "rejected_for_clause": name in direct}
        raw_cases = {"malformed": b"{", "empty_file": b"", "invalid_utf8": b"\xff",
                     "duplicate_key": b'{"assignments": [], "assignments": [], "trace": []}',
                     "nonfinite": b'{"assignments": NaN, "trace": []}'}
        for name, data in raw_cases.items():
            clone(name)
            relative = f"trusted/{name}/plan.json"
            save(relative, data)
            results[name] = evaluate(f, base / relative)
        clone("missing")
        results["missing"] = evaluate(f, base / "trusted/missing/plan.json")
        def crash(_f, _p):
            raise RuntimeError("injected grader crash")
        results["grader_crash"] = evaluate(f, base / "trusted/reference/plan.json", crash)
        ok = all(r["status"] == ("pass" if name in ("reference", "alternate") else
                                "test_fault" if name == "grader_crash" else "model_failure")
                 for name, r in results.items())
        ok = ok and all(r["agree"] for r in cross.values())
        ok = ok and all(r["rejected_for_clause"] for r in coverage.values())
        record = {"level": level, "seed": f["seed"], "policy": f["policy"],
                  "snapshot_hash": snapshot_hash, "hashes": hashes,
                  "built_from": {name: snapshot_hash for name in results},
                  "results": results, "oracle_cross_checks": cross,
                  "clause_test_mutant_coverage": coverage, "ok": ok}
        # Read back every exact persisted file; never trust a write-only manifest.
        if any(digest((base / name).read_bytes()) != sha for name, sha in hashes.items()):
            raise OSError("artifact readback hash mismatch")
        if (base / "snapshot/plan.json").exists():
            raise ValueError("starting snapshot unexpectedly contains a plan")
        report["levels"].append(record)
        report["ok"] = report["ok"] and ok
    report["counts"] = {
        "levels": len(report["levels"]),
        "accepted_witnesses": sum(r["status"] == "pass" for x in report["levels"] for r in x["results"].values()),
        "rejected_submissions": sum(r["status"] == "model_failure" for x in report["levels"] for r in x["results"].values()),
        "grader_crashes_as_faults": sum(r["status"] == "test_fault" for x in report["levels"] for r in x["results"].values()),
        "clause_mutants": sum(len(x["clause_test_mutant_coverage"]) for x in report["levels"]),
        "oracle_cross_checks": sum(len(x["oracle_cross_checks"]) for x in report["levels"])}
    _save(root / "validation.json", encoded(report))
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate", required=True, metavar="PATH", help="empty external artifact directory")
    args = parser.parse_args(argv)
    try:
        result = validate(args.validate)
    except Exception as exc:
        result = {"ok": False, "status": "test_fault", "error": f"{type(exc).__name__}: {exc}"}
    sys.stdout.write(encoded(result).decode())
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

