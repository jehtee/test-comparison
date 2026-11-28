"""Build-only planning checks. No subjects, tuning, pilots, or scored runs."""
import copy
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from comparison import planning as p


class PlanningTests(unittest.TestCase):
    def setUp(self):
        scratch = Path(os.environ.get("COMPARISON_PLANNING_TEST_TMP", str(Path.home() / ".hermes/cache/scratch")))
        scratch.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_exact_ladder_and_frozen_policies(self):
        counts = [(4, 2, 12), (6, 2, 16), (8, 3, 20), (10, 3, 24),
                  (12, 3, 28), (14, 3, 32), (16, 4, 36), (18, 4, 40),
                  (20, 4, 44), (22, 4, 48), (24, 4, 52), (25, 4, 56),
                  (26, 4, 60), (28, 4, 64), (30, 4, 68), (32, 4, 72)]
        previous = set()
        for level, expected in enumerate(counts, 1):
            f, w, a = p.generate(level)
            with self.subTest(level=level):
                self.assertEqual((len(f["jobs"]), len(f["workers"]), f["horizon"]), expected)
                self.assertEqual(sum(len(j["prerequisites"]) for j in f["jobs"]), p.LADDER[level - 1][3])
                self.assertEqual(sum(not j["required"] for j in f["jobs"]), p.LADDER[level - 1][4])
                self.assertEqual(len(f["exclusions"]), p.LADDER[level - 1][5])
                self.assertEqual(len(f["selection_table"]), 2 ** (p.LADDER[level - 1][4] // 2))
                self.assertTrue(previous <= set(p.clauses(level)))
                previous = set(p.clauses(level))
                self.assertEqual({r["clause"] for r in f["requirements"]}, previous)
                self.assertNotEqual(w, a)
                p.audit_fixture(f)

    def test_seeded_constructive_witnesses(self):
        for level in range(1, 17):
            for seed in (0, 1, 1701, 45019, -13):
                f, w, a = p.generate(level, seed)
                with self.subTest(level=level, seed=seed):
                    self.assertEqual(p.generate(level, seed), (f, w, a))
                    for plan in (w, a):
                        self.assertEqual(p.check(f, plan), [])
                        self.assertEqual(p.independent_validate(f, plan), [])
                    self.assertNotEqual(p.generate(level, seed + 1)[0], f)

    def test_clause_mutants(self):
        for level in range(1, 17):
            for seed in (0, 1701, 45019):
                f, w, _ = p.generate(level, seed)
                mutants = p.mutants(f, w)
                self.assertTrue(set(p.clauses(level)) <= mutants.keys())
                for clause, plan in mutants.items():
                    with self.subTest(level=level, seed=seed, clause=clause):
                        errors = p.check(f, plan)
                        self.assertTrue(errors)
                        if clause in p.clauses(level):
                            self.assertIn(clause, errors)
                        self.assertEqual(errors, p.independent_validate(f, plan))

    def test_schema_types_and_unknown_keys(self):
        f, w, _ = p.generate(16)
        bad = [None, [], {}, {"assignments": [], "trace": []}]
        for value in (True, 0.0, "0", None, [], {}):
            for key in ("start", "end"):
                plan = copy.deepcopy(w)
                plan["assignments"][0][key] = value
                bad.append(plan)
        for value in (True, 4, None, [], {}):
            plan = copy.deepcopy(w)
            plan["assignments"][0]["job"] = value
            bad.append(plan)
        for location in ("assignment", "trace"):
            plan = copy.deepcopy(w)
            plan["assignments" if location == "assignment" else "trace"][0]["extra"] = 1
            bad.append(plan)
        for plan in bad:
            self.assertTrue(p.check(f, plan))
            self.assertEqual(p.check(f, plan), p.independent_validate(f, plan))

    def test_trace_completeness_and_correctness(self):
        f, w, _ = p.generate(16)
        variants = []
        plan = copy.deepcopy(w)
        plan["trace"].reverse()
        variants.append(plan)
        plan = copy.deepcopy(w)
        plan["trace"][0]["jobs"] = []
        variants.append(plan)
        plan = copy.deepcopy(w)
        plan["trace"][0]["requirement"] = "unknown"
        variants.append(plan)
        plan = copy.deepcopy(w)
        plan["trace"].append(plan["trace"][0])
        variants.append(plan)
        plan = copy.deepcopy(w)
        plan["trace"][0]["jobs"].append(plan["trace"][0]["jobs"][0])
        variants.append(plan)
        for plan in variants:
            self.assertEqual(p.check(f, plan), ["trace"])
            self.assertEqual(p.independent_validate(f, plan), ["trace"])

    def test_job_set_duplicates_unknown_and_absent_prerequisite(self):
        f, w, _ = p.generate(16)
        variants = [copy.deepcopy(w["assignments"]) for _ in range(3)]
        variants[0].append(copy.deepcopy(variants[0][0]))
        variants[1][0]["job"] = "unknown"
        variants[2].pop(0)
        for aa in variants:
            plan = p.add_trace(f, aa)
            self.assertIn("job_set", p.check(f, plan))
            self.assertEqual(p.check(f, plan), p.independent_validate(f, plan))
        self.assertIn("precedence", p.check(f, p.add_trace(f, variants[2])))

    def test_half_open_boundaries_and_alternate_worker(self):
        f, w, _ = p.generate(1)
        self.assertEqual(w["assignments"][0]["end"], w["assignments"][1]["start"])
        self.assertEqual(p.check(f, w), [])
        plan = copy.deepcopy(w)
        plan["assignments"][1]["worker"] = "W1"
        self.assertEqual(p.check(f, plan), [])
        self.assertEqual(p.independent_validate(f, plan), [])


    def test_submission_file_fault_boundary(self):
        f, w, _ = p.generate(16)
        path = self.root / "plan.json"
        self.assertEqual(p.evaluate(f, path)["violations"], ["missing"])
        for data in (b"", b"{", b"\xff", b"NaN", b'{"x":1,"x":2}'):
            path.write_bytes(data)
            self.assertEqual(p.evaluate(f, path), {"status": "model_failure", "violations": ["schema"]})
        path.write_bytes(p.encoded(w))
        self.assertEqual(p.evaluate(f, path)["status"], "pass")
        def crash(facts, plan):
            raise RuntimeError("intentional")
        self.assertEqual(p.evaluate(f, path, crash)["status"], "test_fault")
        changed = copy.deepcopy(f)
        changed["capacity"] += 1
        self.assertEqual(p.evaluate(changed, path)["status"], "test_fault")
        self.assertEqual(p.evaluate({}, path)["status"], "test_fault")
        self.assertEqual(p.evaluate(f, self.root)["status"], "test_fault")

    def test_independent_random_cross_check(self):
        rng = random.Random(192816)
        for level in (1, 3, 6, 9, 12, 16):
            f, w, _ = p.generate(level)
            for iteration in range(100):
                plan = copy.deepcopy(w)
                for _ in range(3):
                    a = rng.choice(plan["assignments"])
                    key = rng.choice(("start", "end", "worker", "job"))
                    if key in ("start", "end"):
                        a[key] = rng.randint(-3, f["horizon"] + 3)
                    elif key == "worker":
                        a[key] = rng.choice(["unknown"] + [x["id"] for x in f["workers"]])
                    else:
                        a[key] = rng.choice(["unknown"] + [x["id"] for x in f["jobs"]])
                with self.subTest(level=level, iteration=iteration):
                    self.assertEqual(p.check(f, plan), p.independent_validate(f, plan))

    def test_exact_snapshot_validation_cli_and_hash_readback(self):
        root = self.root / "evidence"
        run = subprocess.run([sys.executable, "-m", "comparison.planning", "--validate", str(root)],
                             cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        report = json.loads(run.stdout)
        self.assertTrue(report["ok"])
        self.assertEqual(report, json.loads((root / "validation.json").read_text()))
        self.assertEqual(len(report["levels"]), 16)
        self.assertEqual(report["counts"]["accepted_witnesses"], 32)
        self.assertEqual(report["counts"]["grader_crashes_as_faults"], 16)
        for item in report["levels"]:
            base = root / f"P{item['level']:02}"
            self.assertFalse((base / "snapshot/plan.json").exists())
            public_contract = (base / "snapshot/CONTRACT.md").read_text()
            self.assertNotIn("job i starts at", public_contract)
            self.assertNotIn("generate(level", public_contract)
            for name in item["results"]:
                clone = base / "trusted" / ("reference" if name == "grader_crash" else name)
                for filename in ("facts.json", "prompt.md", "CONTRACT.md"):
                    self.assertEqual((clone / filename).read_bytes(), (base / "snapshot" / filename).read_bytes())
            self.assertTrue(all(x["agree"] for x in item["oracle_cross_checks"].values()))
            self.assertEqual(set(item["clause_test_mutant_coverage"]), set(p.clauses(item["level"])))
            for name, expected in item["hashes"].items():
                self.assertEqual(p.digest((base / name).read_bytes()), expected)
            snapshot = {k: v for k, v in item["hashes"].items() if k.startswith("snapshot/")}
            self.assertEqual(p.digest(p.encoded(snapshot)), item["snapshot_hash"])
            self.assertEqual(set(item["built_from"].values()), {item["snapshot_hash"]})
        with self.assertRaises(ValueError):
            p.validate(root)
        with self.assertRaises(ValueError):
            p.validate(Path(__file__).resolve().parents[1])

    def test_invalid_generator_inputs(self):
        for level in (0, 17, True, "1", 1.0):
            with self.assertRaises(ValueError):
                p.generate(level)
        for seed in (True, "1", 1.0):
            with self.assertRaises(ValueError):
                p.generate(1, seed)  # type: ignore[arg-type] -- deliberately invalid inputs


if __name__ == "__main__":
    unittest.main()
