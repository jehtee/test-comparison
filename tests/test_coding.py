"""Build-only C tests. Never invokes any model, engine or reference agent."""
import copy
import inspect
import json
import os
import re
from pathlib import Path
import shutil
import tempfile
import unittest
from comparison import coding as c


class CodingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"], prefix="coding-tests-")
        cls.root = Path(cls.tmp.name)
        cls.bundle = cls.root / "C16"
        cls.manifest = c.generate(16, cls.bundle)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def reference(self, level=16):
        namespace = {}
        exec(c.reference_source(level), namespace)
        return namespace["Ledger"]()

    def test_exact_ladder(self):
        counts = [3, 3, 4, 5, 6, 7, 7, 8, 9, 10, 10, 10, 10, 10, 10, 10]
        for level in range(1, 17):
            self.assertEqual(len(c.clause_ids(level)), 2 * level + 4)
            self.assertEqual(sum(t <= level for t, _, _ in c.OPERATIONS), counts[level - 1])
        for value in [True, 0, 17, "1"]:
            with self.assertRaises(ValueError):
                c.clause_ids(value)

    def test_exact_skeleton_and_reference_signatures(self):
        for level in range(1, 17):
            ns = {}
            exec(c.skeleton_source(level), ns)
            reference = self.reference(level)
            names = {n for t, n, _ in c.OPERATIONS if t <= level}
            self.assertEqual({n for n in vars(type(reference)) if not n.startswith("_")}, names)
            self.assertEqual({n for n in vars(ns["Ledger"]) if not n.startswith("_")}, names)
            for name in names:
                self.assertEqual(inspect.signature(getattr(type(reference), name)),
                                 inspect.signature(getattr(ns["Ledger"], name)))

    def test_low_contracts_do_not_name_later_operations(self):
        forbidden = r'\b(batch|apply|cancel|transfer|advance|restore|snapshot|history|version)\b'
        for level in (1, 2):
            with self.subTest(level=level):
                self.assertIsNone(re.search(forbidden, c.contract(level), re.I))
        self.assertNotIn("ValueError('invalid')", c.contract(1))
        self.assertIn("ValueError('invalid')", c.contract(2))

    def test_resize_completion_sites_cover_cumulative_clauses(self):
        previous = set()
        for level in range(1, 17):
            gaps = c.completion_gaps(level)
            ids = {ident for group in gaps.values() for ident in group}
            self.assertEqual(ids, set(c.clause_ids(level)))
            self.assertTrue(previous <= ids)
            self.assertGreaterEqual(len(gaps), 6)
            self.assertLess(len(gaps), len(c.reference_source(level).splitlines()))
            compile(c.skeleton_source(level), 'ledger.py', 'exec')
            previous = ids

    def test_snapshot_baseline_and_copy(self):
        x = self.reference()
        self.assertEqual(x.snapshot(), {"balances": {}, "reservations": {}, "versions": {},
            "clock": 0, "revision": 0, "history": [{}], "seen": {}})
        x.create("a", 10)
        s = x.snapshot()
        s["balances"]["a"] = 500
        self.assertEqual(x.snapshot()["balances"], {"a": 10})

    def test_manual_arithmetic_and_history(self):
        x = self.reference()
        self.assertEqual(x.create("a", 10), 10)
        self.assertEqual(x.reserve("a", "r", 3), 7)
        self.assertEqual(x.release("r"), 10)
        self.assertEqual(x.version("a"), 3)
        self.assertEqual([x.version("a", at) for at in [1, 2, 3]], [10, 7, 10])
        for at in [0, -1, True, 4]:
            with self.assertRaisesRegex(ValueError, "invalid"):
                x.version("a", at)

    def test_atomic_nested_failure_including_cache(self):
        x = self.reference()
        x.create("a", 10)
        before = x.snapshot()
        with self.assertRaises(ValueError):
            x.batch([c.event("apply", "id", c.event("reserve", "a", "r", 2)),
                     c.event("batch", [c.event("reserve", "a", "bad", 100)])])
        self.assertEqual(x.snapshot(), before)
        self.assertEqual(x.apply("id", c.event("reserve", "a", "r", 2)), 8)

    def test_cache_event_equality_is_type_sensitive(self):
        for maker in [self.reference, lambda: c.Oracle(16)]:
            x = maker()
            run = x.run if isinstance(x, c.Oracle) else lambda op, args: getattr(x, op)(*args)
            run("create", ["a", 10])
            run("apply", ["id", c.event("reserve", "a", "r", 1)])
            with self.assertRaises(ValueError):
                run("apply", ["id", c.event("reserve", "a", "r", True)])

    def test_idempotent_expiry_and_cancel(self):
        x = self.reference()
        x.create("a", 10)
        e = c.event("reserve", "a", "r", 3, 2)
        self.assertEqual(x.apply("id", e), 7)
        self.assertEqual(x.apply("time", c.event("advance", 2)), 2)
        self.assertEqual(x.apply("id", e), 7)
        self.assertEqual(x.snapshot()["balances"]["a"], 10)
        self.assertEqual(x.version("a"), 3)
        x.reserve("a", "cancelled", 2, 4)
        x.cancel("cancelled")
        x.apply("time2", c.event("advance", 4))
        self.assertEqual(x.version("a"), 5)

    def test_transfer_conserves_and_expected(self):
        x = self.reference()
        x.create("a", 20)
        x.create("b", 0)
        before = x.snapshot()
        with self.assertRaises(ValueError):
            x.transfer("a", "b", 3, {"a": 1, "b": 2})
        self.assertEqual(x.snapshot(), before)
        self.assertEqual(x.transfer("a", "b", 3, {"a": 1, "b": 1}), [17, 3])
        self.assertEqual(sum(x.snapshot()["balances"].values()), 20)
        self.assertEqual([x.version("a"), x.version("b")], [2, 2])

    def test_reference_accepted_external_fresh_process(self):
        result = c.grade(self.bundle / "reference/ledger.py", 16, self.bundle)
        self.assertEqual(result["class"], "pass", result)
        self.assertEqual(result["passed_clauses"], 36)

    def test_every_mutant_uniquely_constructible(self):
        for level in range(1, 17):
            source = c.reference_source(level)
            for ident in c.clause_ids(level):
                old, new = c.MUTATIONS[ident]
                self.assertEqual(source.count(old), 1, (level, ident))
                compile(source.replace(old, new), ident, "exec")

    def test_generated_sequences_reproducible_and_disjoint(self):
        self.assertEqual(c.scenarios(16, 8), c.scenarios(16, 8))
        self.assertNotEqual(c.scenarios(16, 8)[-1], c.scenarios(16, 9)[-1])
        ids = [s["id"] for s in c.scenarios(16)]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[:36], c.clause_ids(16))

    def test_immutable_oracle_changed_is_fault(self):
        copy_bundle = self.root / "corrupt"
        shutil.copytree(self.bundle, copy_bundle)
        (copy_bundle / "oracle.json").write_text("{}")
        self.assertEqual(c.grade(copy_bundle / "reference/ledger.py", 16, copy_bundle)["class"], "test_fault")

    def test_wrong_level_is_fault(self):
        self.assertEqual(c.grade(self.bundle / "reference/ledger.py", 15, self.bundle)["class"], "test_fault")

    def test_start_mutation_invalidates_gate(self):
        copy_bundle = self.root / "changed-start"
        shutil.copytree(self.bundle, copy_bundle)
        (copy_bundle / "start/CONTRACT.md").write_text("changed")
        self.assertEqual(c.grade(copy_bundle / "reference/ledger.py", 16, copy_bundle)["class"], "test_fault")

    def test_grader_crash_is_test_fault(self):
        copy_bundle = self.root / "crash"
        shutil.copytree(self.bundle, copy_bundle)
        worker = copy_bundle / "worker.py"
        worker.write_text("raise RuntimeError('injected')\n")
        manifest = json.loads((copy_bundle / "manifest.json").read_text())
        manifest["trusted_hashes"]["worker.py"] = c.digest(worker.read_bytes())
        (copy_bundle / "manifest.json").write_bytes(c.encoded(manifest))
        result = c.grade(copy_bundle / "reference/ledger.py", 16, copy_bundle)
        self.assertEqual(result["class"], "test_fault")
        self.assertEqual(result["reason"], "grader_process_crash")

    def test_missing_empty_and_malformed_are_not_faults(self):
        for name, contents in [("empty", ""), ("malformed", "def broken(:\n")]:
            path = self.root / (name + ".py")
            path.write_text(contents)
            self.assertEqual(c.grade(path, 16, self.bundle)["class"], "model_failure")
        self.assertEqual(c.grade(self.root / "missing.py", 16, self.bundle)["class"], "model_failure")

    def test_exception_message_only_difference_passes(self):
        path = self.root / "different-message.py"
        source = c.reference_source(16)
        self.assertIn('ValueError("invalid")', source)
        path.write_text(source.replace('ValueError("invalid")', 'ValueError("different wording")'))
        result = c.grade(path, 16, self.bundle)
        self.assertEqual(result["class"], "pass", result)

    def test_different_exception_type_fails(self):
        path = self.root / "different-error.py"
        source = c.reference_source(16)
        path.write_text(source.replace('raise ValueError("invalid")', 'raise TypeError("invalid")'))
        result = c.grade(path, 16, self.bundle)
        self.assertEqual(result["class"], "model_failure", result)
        self.assertIn("C01", result["failed_tests"])

    def test_numeric_result_types_not_coerced(self):
        path = self.root / "floats.py"
        source = c.reference_source(16)
        self.assertIn("return capacity", source)
        path.write_text(source.replace("return capacity", "return float(capacity)"))
        result = c.grade(path, 16, self.bundle)
        self.assertEqual(result["class"], "model_failure")
        self.assertIn("C01", result["failed_tests"])

    def test_c1_contract_signatures_and_optional_trailing_parameters(self):
        bundle = self.root / "C1-signatures"
        c.generate(1, bundle)
        full = c.reference_source(1)
        exact = full
        for name, signature in c.api_signatures(1):
            full_signature = next(sig for _, n, sig in c.OPERATIONS if n == name)
            exact = exact.replace(f"def {name}(self, {full_signature}):",
                                  f"def {name}(self, {signature}):\n        expires = expected = None")
            self.assertIn(f"- `{name}({signature})`", c.contract(1))
        cases = [
            ("exact", exact, "pass"),
            ("reference", full, "pass"),
            ("broken", exact.replace("return capacity", "return -1"), "model_failure"),
            ("optional", exact.replace("resource, capacity):", "resource, capacity, extra=None):"), "pass"),
            ("required", exact.replace("resource, capacity):", "resource, capacity, extra):"), "model_failure"),
            ("variadic", exact.replace("resource, capacity):", "resource, capacity, *extra):"), "model_failure"),
            ("wrong-default", exact.replace("resource, capacity):", "resource, capacity=0):"), "model_failure"),
            ("wrong-name", exact.replace("def release(self, reservation):", "def release(self, other):"), "model_failure"),
        ]
        for name, source, status in cases:
            with self.subTest(name=name):
                path = self.root / (name + "-C1.py")
                path.write_text(source)
                result = c.grade(path, 1, bundle)
                self.assertEqual(result["class"], status, result)
                if status == "pass" or name == "broken":
                    self.assertNotIn("submission_error", result["stdout"])
                else:
                    self.assertIn("submission_error", result["stdout"])

    def test_exact_contract_reference_and_broken_reference_all_levels(self):
        for level in range(1, 17):
            with self.subTest(level=level):
                bundle = self.root / f'exact-C{level}'
                c.generate(level, bundle)
                source = c.reference_source(level)
                for name, signature in c.api_signatures(level):
                    full = dict(c.api_signatures(level, full=True))[name]
                    missing = [p.split('=')[0] for p in full.split(', ')
                               if p not in signature.split(', ')]
                    defaults = ''.join(f'        {p} = None\n' for p in missing)
                    source = source.replace(f'def {name}(self, {full}):\n',
                                            f'def {name}(self, {signature}):\n' + defaults)
                    self.assertIn(f'- `{name}({signature})`', c.contract(level))
                for label, text, status in [
                        ('exact', source, 'pass'),
                        ('broken', source.replace('return capacity', 'return -1'), 'model_failure')]:
                    path = self.root / f'{label}-level-{level}.py'
                    path.write_text(text)
                    grade = c.grade(path, level, bundle)
                    self.assertEqual(grade['class'], status, grade)
                for case in c.scenarios(level):
                    for op, args, kwargs in case['calls']:
                        if not op.startswith('$'):
                            parameters = dict(c.api_signatures(level))[op].split(', ')
                            self.assertEqual(len(args), sum('=' not in p for p in parameters))
                            self.assertTrue(set(kwargs) <= {p.split('=')[0] for p in parameters if '=' in p})

    def test_per_level_api_and_full_reference_at_thresholds(self):
        for level in (5, 6, 10, 11, 13, 14):
            with self.subTest(level=level):
                worker = self.root / "threshold-worker.py"
                worker.write_text(c.WORKER)
                for full in (False, True):
                    path = self.root / "threshold-api.py"
                    methods = [f"    def {name}(self, {signature}): pass\n"
                               for name, signature in c.api_signatures(level, full=full)]
                    path.write_text("class Ledger:\n" + "".join(methods))
                    result = c._worker(path, level, [], worker, 20)
                    self.assertEqual(result.get("data"), {"outcomes": {}},
                                     {k: v for k, v in result.items() if k != "stdout"})
                for name, signature in c.api_signatures(level):
                    self.assertIn(f"- `{name}({signature})`", c.contract(level))

    def test_signature_mismatch_rejected(self):
        path = self.root / "wrong-signature.py"
        path.write_text(c.reference_source(16).replace("def create(self, resource, capacity):",
                                                     "def create(self, resource, capacity=0):"))
        self.assertEqual(c.grade(path, 16, self.bundle)["class"], "model_failure")

    def test_annotations_and_dataclasses_supported(self):
        path = self.root / "annotated.py"
        source = "from dataclasses import dataclass\n@dataclass\nclass Helper:\n    x: int\n"
        source += c.reference_source(16).replace("def create(self, resource, capacity):",
                                               "def create(self, resource: str, capacity: int) -> int:")
        path.write_text(source)
        self.assertEqual(c.grade(path, 16, self.bundle)["class"], "pass")

    def test_generate_refuses_repository_artifacts(self):
        with self.assertRaises(ValueError):
            c.generate(1, Path(c.__file__).resolve().parent / "bad-test-artifact")

    def test_cli_existing_output_not_modified(self):
        before = c.tree_hash(self.bundle)
        result = c.subprocess.run([c.sys.executable, "-m", "comparison.coding", "--validate", str(self.bundle)],
                                  capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(c.tree_hash(self.bundle), before)

    def test_collector_only_copies_code(self):
        workspace = self.root / "workspace"
        shutil.copytree(self.bundle / "reference", workspace)
        result = c.collect_submission(workspace, self.bundle, self.root / "collected")
        self.assertEqual(result["class"], "collected", result)
        self.assertEqual(sorted(p.name for p in (self.root / "collected").iterdir()), ["ledger.py"])
        self.assertEqual(c.grade(result["submission"], 16, self.bundle)["class"], "pass")

    def test_collector_protected_inputs(self):
        workspace = self.root / "bad-workspace"
        shutil.copytree(self.bundle / "reference", workspace)
        (workspace / "test_public.py").write_text("# changed")
        result = c.collect_submission(workspace, self.bundle, self.root / "bad-collected")
        self.assertEqual(result["class"], "test_fault")
        self.assertFalse((self.root / "bad-collected").exists())

    def test_collector_path_escape(self):
        workspace = self.root / "linked-workspace"
        shutil.copytree(self.bundle / "start", workspace)
        (workspace / "ledger.py").unlink()
        (workspace / "ledger.py").symlink_to(self.bundle / "reference/ledger.py")
        result = c.collect_submission(workspace, self.bundle, self.root / "linked-collected")
        self.assertEqual(result["class"], "model_failure")

    def test_snapshot_schema_oracle_agreement(self):
        x, oracle = self.reference(), c.Oracle(16)
        x.create("a", 10)
        s = x.snapshot()
        self.assertEqual(oracle.validated(s), s)
        for field, bad in [("clock", True), ("history", []), ("seen", {"x": []})]:
            candidate = copy.deepcopy(s)
            candidate[field] = bad
            with self.assertRaises(ValueError):
                x.snapshot(candidate)
            with self.assertRaises(ValueError):
                oracle.validated(candidate)

    def test_unknown_expected_resource_is_invalid_not_keyerror(self):
        x = self.reference()
        x.create("a", 10)
        with self.assertRaisesRegex(ValueError, "invalid"):
            x.apply("id", c.event("reserve", "a", "r", 1), {"missing": 1})

    def test_early_nested_batch_rejected_and_rolled_back(self):
        x = self.reference(3)
        x.create("a", 10)
        with self.assertRaises(ValueError):
            x.batch([c.event("reserve", "a", "r", 2), c.event("batch", [])])
        self.assertEqual(x.reserve("a", "r", 10), 0)


if __name__ == "__main__":
    unittest.main()
