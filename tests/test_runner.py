"""Synthetic runner selftests only: no subject, host, or inference calls."""
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from comparison.isolation import TestFault, Workspace, sandbox_command
from comparison.runner import (CONTROLS, SUBJECTS, Journal, JournalError, LocalSink,
                               Notifier, Runner, Watchdog, monitor_process, queue_cells)
from comparison.results import summary, read_events, _pairs
from comparison.page import render


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="runner-selftest-", dir=str(Path(os.environ["TMPDIR"]).resolve()))
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.journal = Journal(self.root / "journal.jsonl")
        self.runner = Runner(self.journal)

    def cells(self):
        models = (*SUBJECTS, *CONTROLS)
        return queue_cells("selftest", dict.fromkeys(models, "synthetic-setup"),
                           {m: "ollama" if m == "inkling-2-mini" else "mlx" for m in models})

    def one(self):
        cell = self.cells()[0]
        self.runner.enqueue([cell])
        for phase in ("loading", "ready", "running"):
            self.runner.transition(cell["attempt_id"], phase)
        return cell

    def test_exact_independent_queue(self):
        cells = self.cells()
        self.assertEqual(len(cells), 768)
        self.assertEqual(len({c["attempt_id"] for c in cells}), 768)
        expected = [(m, r, f, l) for m in (*SUBJECTS, *CONTROLS)
                    for r in range(1, 4) for f in ("P", "C") for l in range(1, 17)]
        self.assertEqual([(c["model"], c["replicate"], c["family"], c["level"]) for c in cells], expected)
        self.runner.enqueue(cells[:2])
        a = self.runner.next()["attempt_id"]
        self.runner.outcome(a, "model_failure", reason="synthetic incorrect plan")
        self.assertEqual(self.runner.next()["attempt_id"], cells[1]["attempt_id"])

    def test_fsync_chain_torn_recovery_and_corruption(self):
        with patch("comparison.runner.os.fsync", wraps=os.fsync) as fsync:
            first = self.journal.append("custom", text="<script>")
            self.assertGreaterEqual(fsync.call_count, 2)
        with self.journal.path.open("ab") as handle:
            handle.write(b'{"partial":')
        self.assertEqual(Journal(self.journal.path).read(), [first])
        tails = list(self.root.glob("journal.jsonl.torn-*"))
        self.assertEqual(len(tails), 1)
        self.assertEqual(tails[0].read_bytes(), b'{"partial":')
        second = self.journal.append("custom", number=2)
        self.assertEqual(second["prev"], first["hash"])
        raw = self.journal.path.read_bytes().replace(b'"number":2', b'"number":9')
        self.journal.path.write_bytes(raw)
        with self.assertRaises(JournalError):
            self.journal.read()
        with self.assertRaises(JournalError):
            self.journal.append("custom")

    def test_append_only_adjudication_repair_and_recovery(self):
        cell = self.one()
        a = cell["attempt_id"]
        self.assertIsNone(self.runner.next())
        self.runner.recover()
        self.assertEqual(self.runner.state()["cells"][cell["cell_id"]]["outcome"], "test_fault")
        self.assertIn(cell["route"], self.runner.state()["paused"])
        with self.assertRaises(ValueError):
            self.runner.retry(cell["cell_id"], "repair")
        self.runner.adjudicate(a, "test_fault", "synthetic sponsor", "injected interruption")
        previous = self.journal.path.read_bytes()
        self.runner.adjudicate(a, "test_fault", "synthetic sponsor", "confirmed after transcript review")
        self.assertTrue(self.journal.path.read_bytes().startswith(previous))
        retry = self.runner.retry(cell["cell_id"], "same seed/setup; actor stopped")
        self.assertIsNone(self.runner.next())
        self.journal.append("route_resume", route=cell["route"], authorization="actor cleanup verified")
        self.assertEqual(self.runner.next()["attempt_id"], retry)
        self.assertEqual(len(self.runner.state()["attempts"]), 2)
        self.assertEqual(self.runner.state()["attempts"][a]["outcome"], "test_fault")

    def test_route_fault_pauses_only_one_route(self):
        cells = self.cells()
        other = next(c for c in cells if c["route"] == "ollama")
        self.runner.enqueue([cells[0], cells[1], other])
        self.journal.append("route_pause", route="mlx", reason="injected outage")
        self.assertEqual(self.runner.next()["attempt_id"], other["attempt_id"])

    def test_phase_transition_validation(self):
        c = self.one()
        with self.assertRaises(ValueError):
            self.runner.transition(c["attempt_id"], "ready")
        self.runner.transition(c["attempt_id"], "grading")
        self.runner.outcome(c["attempt_id"], "pass", decode_tps=25)
        with self.assertRaises(ValueError):
            self.runner.outcome(c["attempt_id"], "model_failure")

    def test_watchdog_progress_not_fixed_clock_and_heartbeat_ignored(self):
        now = [0.0]
        watch = Watchdog(10000, clock=lambda: now[0], window=0.06)
        self.assertEqual(Watchdog(None).window, 300)
        for counter in range(100):
            now[0] += 0.05
            self.assertIsNone(watch.observe("running", {"stream_bytes": counter}))
        now[0] += 0.07
        self.assertEqual(watch.observe("grading", {"stream_bytes": 99, "heartbeat": 1000}), "inactivity")
        self.assertEqual(watch.observe("other", {"stream_bytes": 99, "checks": 1}), "inactivity")

    def test_watchdog_noop_and_alternating_failing_cycles(self):
        watch = Watchdog(1000, loop_limit=3)
        for index in range(6):
            reason = watch.observe("running", {"decode_tokens": index, "completed_tools": index},
                                   {"signature": "AB"[index % 2], "changed": False, "ok": False})
        self.assertEqual(reason, "repetition")
        watch.observe("running", {}, {"signature": "AB", "changed": True, "ok": True})
        self.assertIsNone(watch.observe("running", {}, {"signature": "A", "changed": False, "ok": True}))
        self.assertIsNone(watch.observe("running", {"generated_tokens": 1000}))

    def short_watchdog(self, ceiling=100000):
        return Watchdog(ceiling, window=0.3)

    def run_actor(self, script, progress, health=True, ceiling=100000, watch=None):
        c = self.one()
        if watch is None:
            watch = self.short_watchdog(ceiling)
        result = monitor_process([sys.executable, "-c", script], self.root,
                                 self.root / "actor.log", self.runner, c["attempt_id"],
                                 watch, progress, lambda route: health,
                                 notifier=Notifier(self.journal, LocalSink(self.root / "notices.jsonl")))
        return result, self.runner.state()["cells"][c["cell_id"]]

    def test_actual_hung_process_and_descendant_cancelled(self):
        pidfile = self.root / "child.pid"
        script = ("import subprocess,time; p=subprocess.Popen(['/bin/sleep','60']); "
                  f"open({str(pidfile)!r},'w').write(str(p.pid)); time.sleep(60)")
        result, c = self.run_actor(script, lambda: {"phase": "running", "counters": {}}, health=False)
        self.assertEqual(result["outcome"], "test_fault")
        self.assertEqual(c["provisional"]["reason"], "inactivity")
        self.assertNotIn(c["route"], self.runner.state()["paused"])
        child = int(pidfile.read_text())
        status = subprocess.run(["/bin/ps", "-o", "stat=", "-p", str(child)],
                                capture_output=True, text=True).stdout.strip()
        self.assertTrue(not status or status.startswith("Z"), status)
        actor = next(e["data"]["pid"] for e in self.journal.read() if e["kind"] == "actor")
        with self.assertRaises(ProcessLookupError):
            os.kill(actor, 0)

    def test_repetition_without_trusted_broker_is_test_fault(self):
        result, c = self.run_actor("import time; time.sleep(60)", lambda: {
            "phase": "running", "counters": {},
            "tool": {"signature": "read-same-input", "changed": False, "ok": True}})
        self.assertEqual(result["outcome"], "test_fault")
        self.assertEqual(c["state"], "provisional")

    def test_generation_count_does_not_end_cell(self):
        counter = [0]
        def progress():
            counter[0] += 1
            return {"phase": "running", "counters": {"decode_tokens": counter[0]}}
        result, c = self.run_actor("import time; time.sleep(0.15)", progress, ceiling=4)
        self.assertEqual(result["outcome"], "pass")
        self.assertEqual(result['reason'], 'normal_exit')

    def test_actual_stream_bytes_exceed_inactivity_window(self):
        counter = [0]
        def progress():
            counter[0] += 1
            return {'phase': 'decode', 'counters': {'stream_bytes': counter[0]}}
        result, _ = self.run_actor('import time; time.sleep(1)', progress)
        self.assertEqual(result['reason'], 'normal_exit')

    def test_child_cpu_twenty_seconds_without_stream_or_log_is_live(self):
        burn = ('import time; end = time.monotonic() + 20\n'
                'while time.monotonic() < end: pass')
        script = ('import subprocess,sys; '
                  f'subprocess.run([sys.executable, "-c", {burn!r}], check=True)')
        result, _ = self.run_actor(script, lambda: {'phase': 'tool', 'counters': {}},
                                   watch=Watchdog(None, window=0.5))
        self.assertEqual(result, {'outcome': 'pass', 'reason': 'normal_exit', 'returncode': 0})
        self.assertEqual((self.root / 'actor.log').stat().st_size, 0)
        observations = [e['time'] for e in self.journal.read() if e['kind'] == 'progress']
        self.assertGreaterEqual(observations[-1] - observations[0], 20)

    def test_sigstopped_worker_stalls_after_inactivity_window(self):
        watch, poll = Watchdog(None, window=0.4), 0.1
        cell = self.one()
        result = monitor_process(
            [sys.executable, '-c', 'import os,signal; os.kill(os.getpid(),signal.SIGSTOP)'],
            self.root, self.root / 'stopped.log', self.runner, cell['attempt_id'], watch,
            lambda: {'phase': 'tool', 'counters': {}}, lambda route: True, poll=poll)
        self.assertEqual(result['reason'], 'inactivity')
        stopped = next(e['data'] for e in self.journal.read() if e['kind'] == 'watchdog_stop')
        self.assertGreaterEqual(stopped['idle_seconds'], watch.window)

    def test_inactivity_boundary_uses_injected_clock(self):
        now = [0.0]
        watch = Watchdog(None, clock=lambda: now[0], window=4)
        now[0] = 3.0
        self.assertIsNone(watch.observe('tool'))
        now[0] = 4.0
        self.assertEqual(watch.observe('tool'), 'inactivity')

    def test_workspace_mtime_is_liveness(self):
        workspace = self.root / 'workspaces'
        workspace.mkdir()
        script = (f'import pathlib,time; p=pathlib.Path({str(workspace / "file")!r}); '
                  'exec("for i in range(10):\\n p.touch(); time.sleep(0.1)")')
        result, _ = self.run_actor(script, lambda: {'phase': 'tool', 'counters': {}})
        self.assertEqual(result['reason'], 'normal_exit')

    def test_notifier_retries_confirmation_and_restart(self):
        sink = LocalSink(self.root / "sink.jsonl")
        calls = []
        class Flaky:
            def deliver(self, notice):
                calls.append(notice)
                if len(calls) < 3:
                    raise OSError("injected delivery failure")
                return sink.deliver(notice)
        notice_id = Notifier(self.journal, Flaky()).send("round-stopped", counts={"test_fault": 1}, report="local")
        self.assertEqual(len(calls), 3)
        self.assertTrue(self.runner.state()["notices"][notice_id]["confirmed"])
        Notifier(self.journal, Flaky()).retry()
        self.assertEqual(len(calls), 3)
        self.assertEqual(len(sink.journal.read()), 1)
        sink.deliver(calls[0])
        self.assertEqual(len(sink.journal.read()), 1)
        missing = Notifier(self.journal).send("start")
        self.assertFalse(self.runner.state()["notices"][missing]["confirmed"])
        Notifier(self.journal, sink).retry()
        self.assertTrue(self.runner.state()["notices"][missing]["confirmed"])
        self.assertEqual(self.runner.state()["notices"][missing]["channel"], "local-only")

    def workspace(self, planning=True):
        start = self.root / ("p-start" if planning else "c-start")
        start.mkdir()
        (start / "facts.json").write_text('{"synthetic":true}')
        if not planning:
            (start / "ledger.py").write_text("# skeleton\n")
        return Workspace(self.root / "workspaces", start,
                         ["plan.json" if planning else "ledger.py"])

    def test_workspace_snapshot_declarative_collection_and_hashes(self):
        ws = self.workspace()
        self.assertNotEqual(ws.path, ws.start)
        self.assertEqual(ws.read("facts.json"), '{"synthetic":true}')
        ws.write("plan.json", '{"assignments":[],"trace":[]}')
        self.assertEqual(len(ws.hashes()), 2)
        collected = ws.collect(self.root / "collected")
        self.assertEqual((collected / "plan.json").read_text(), ws.read("plan.json"))
        with self.assertRaises(TestFault):
            ws.collect(collected)
        with self.assertRaises(TestFault):
            Workspace(Path.cwd(), ws.start, ["plan.json"])
        for value in ("../../secret", "/etc/passwd", "./facts.json", "a/../facts.json"):
            with self.assertRaises(TestFault):
                ws.read(value)
        for value in ("print('execute')", '[]', '{"x":NaN}', '{"x":1,"x":2}', '{"x":1e999}'):
            with self.assertRaises(ValueError):
                ws.write("plan.json", value)
        with self.assertRaises(TestFault):
            ws.write("facts.json", "changed")
        with self.assertRaises(TestFault):
            ws.write("solver.py", "pass")
        with self.assertRaises(TestFault):
            sandbox_command(["/bin/sh"], ws)

    def test_protected_changes_and_symlinks_and_executables_rejected(self):
        ws = self.workspace()
        protected = ws.path / "facts.json"
        protected.chmod(0o600)
        protected.write_text("tampered")
        with self.assertRaises(TestFault):
            ws.collect(self.root / "tampered-collect")
        with self.assertRaises(TestFault):
            ws.hashes()
        protected.write_text('{"synthetic":true}')
        protected.chmod(0o400)
        (ws.path / "escape").symlink_to(self.root)
        with self.assertRaises(TestFault):
            ws.read("escape/anything")
        (ws.path / "escape").unlink()
        ws.write("plan.json", '{}')
        (ws.path / "plan.json").chmod(0o700)
        with self.assertRaises(TestFault):
            ws.collect(self.root / "executable-collect")
        (ws.path / "plan.json").chmod(0o600)
        (ws.path / "solver.py").write_text("pass")
        with self.assertRaises(TestFault):
            ws.hashes()

    def test_actual_sandbox_denies_repo_trusted_network_and_protected_writes(self):
        ws = self.workspace(False)
        try:
            argv = sandbox_command(["/bin/sh", "-c", ":"], ws)
        except TestFault as exc:
            # A broken sandbox must block C. On supported build host this MUST pass.
            if sys.platform == "darwin" and Path("/usr/bin/sandbox-exec").exists():
                self.fail(str(exc))
            self.assertIn("unavailable", str(exc))
            return
        profile_argv = argv[:-3]
        targets = [Path.cwd() / "DESIGN.md", ws.start / "facts.json"]
        trusted = self.root / "trusted-canary"
        trusted.write_text("private")
        targets.append(trusted)
        env = {"PATH": "/usr/bin:/bin", "HOME": str(ws.path), "TMPDIR": str(ws.path)}
        for target in targets:
            process = subprocess.run(profile_argv + ["/bin/cat", str(target)], cwd=ws.path,
                                     env=env, capture_output=True)
            self.assertNotEqual(process.returncode, 0, str(target))
            self.assertEqual(process.stdout, b"")
        protected = ws.path / "facts.json"
        result = subprocess.run(profile_argv + ["/bin/sh", "-c", 'printf bad > "$1"', "write", str(protected)],
                                cwd=ws.path, env=env, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(protected.read_text(), '{"synthetic":true}')
        result = subprocess.run(profile_argv + ["/bin/sh", "-c", 'printf valid > ledger.py'],
                                cwd=ws.path, env=env, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((ws.path / "ledger.py").read_text(), "valid")
        # sandbox_command already performed a live TCP denial assertion.
        with patch("comparison.isolation.sys.platform", "not-macos"):
            with self.assertRaises(TestFault):
                sandbox_command(["/bin/sh"], ws)

    def test_sandbox_probe_requires_reachable_unsandboxed_listener(self):
        from comparison.isolation import _sandbox_probe
        from unittest.mock import call
        ws = self.workspace(False)
        with patch("socket.socket") as socket_factory, patch("comparison.isolation.subprocess.run") as run:
            listener = socket_factory.return_value.__enter__.return_value
            listener.bind.side_effect = [OSError("port occupied"), None]
            listener.getsockname.return_value = ("127.0.0.1", 18081)
            run.return_value = subprocess.CompletedProcess([], 1, b"", b"baseline denied")
            with self.assertRaisesRegex(TestFault, "unsandboxed baseline failed.*baseline denied"):
                _sandbox_probe(["/usr/bin/sandbox-exec"], ws)
            self.assertEqual(listener.bind.call_args_list,
                             [call(("127.0.0.1", 18080)), call(("127.0.0.1", 18081))])
            run.assert_called_once()
            self.assertEqual(run.call_args[0][0],
                             ["/usr/bin/nc", "-z", "-G", "1", "127.0.0.1", "18081"])

    def test_sandbox_probe_fails_closed_when_permitted_ports_unavailable(self):
        from comparison.isolation import _sandbox_probe
        from unittest.mock import call
        ws = self.workspace(False)
        with patch("socket.socket") as socket_factory, patch("comparison.isolation.subprocess.run") as run:
            listener = socket_factory.return_value.__enter__.return_value
            listener.bind.side_effect = OSError("bind denied")
            with self.assertRaisesRegex(TestFault, "no permitted loopback port"):
                _sandbox_probe(["/usr/bin/sandbox-exec"], ws)
            self.assertEqual(listener.bind.call_args_list,
                             [call(("127.0.0.1", port)) for port in range(18080, 18090)])
            run.assert_not_called()

    def test_results_matrix_independent_scores_and_incomplete_no_ranks(self):
        cells = self.cells()
        self.runner.enqueue(cells)
        model = SUBJECTS[0]
        for c in cells[:96]:
            passed = c["level"] != 3  # Every higher rung still counts independently.
            self.journal.append("provisional", attempt_id=c["attempt_id"],
                                outcome="pass" if passed else "model_failure", decode_tps=30,
                                evidence="<script>alert('x')</script>")
            self.journal.append("sponsor", attempt_id=c["attempt_id"],
                                outcome="pass" if passed else "model_failure",
                                sponsor="synthetic", rationale="test-only")
        self.journal.append("model", model=model, gates={"initial": "not run"},
                            revision="<img src=x onerror=alert(1)>", setup={"hash": "frozen"})
        result = summary(read_events(self.journal.path))
        for family in ("P", "C"):
            self.assertEqual(result["stats"][family][model]["totals"], [15, 15, 15])
            self.assertEqual(result["stats"][family][model]["median"], 15)
            self.assertEqual(result["stats"][family][model]["spread"], 0)
            self.assertIsNone(result["comparisons"][family]["final_tiers"])
            self.assertEqual(len(result["matrix"][CONTROLS[1]][family]), 16)
        verdicts = json.loads((Path(__file__).resolve().parents[1] /
                               "results/gate-verdicts.json").read_text())
        with patch('comparison.page._load', side_effect=[{'scored': {model: {
                'planning': [{'status': 'pass', 'score': 15, 'note': '<script>alert(1)</script>'}] * 3,
                'coding': [{'status': 'pass', 'score': 15, 'note': '<img src=x onerror=alert(1)>'}] * 3}}}, {}, {}, verdicts]), \
                patch('comparison.page.discover_runs', return_value=[]), \
                patch('comparison.page.ARTIFACTS', self.root), \
                patch('comparison.page._timing_table', return_value=''):
            page = render()
        self.assertNotIn("<script>alert", page)
        self.assertNotIn("<img src=x", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("default setup", page)
        self.assertIn("not ranked", page)
        self.assertIn("Out at the gate", page)
        self.assertIn("scored round", page)
        self.assertIn('Sonnet', page)

    def test_pairwise_strict_spreads_speed_and_cycles(self):
        stats = {
            "A": {"median": 10, "spread": 0, "decode_tps": 10},
            "B": {"median": 9, "spread": 1, "decode_tps": 20},
            "C": {"median": 8, "spread": 0, "decode_tps": 30},
        }
        pairs, cycles, tiers = _pairs(stats, list(stats))
        self.assertFalse(pairs[0]["counted"])  # gap == B spread must NOT count
        self.assertEqual(pairs[0]["reason"], "speed-decided")
        self.assertEqual(pairs[1]["winner"], "A")  # counted gap overrides speed
        self.assertEqual(set(cycles), {"A", "B", "C"})
        self.assertEqual(tiers, [])

    def test_complete_controls_do_not_gate_and_faults_do_not_count(self):
        cells = self.cells()
        self.runner.enqueue(cells)
        for model in SUBJECTS[2:]:
            self.journal.append("model", model=model, excluded=True, exclusion="synthetic gate exclusion")
        for c in cells[:192]:
            passed = c["level"] <= (10 if c["model"] == SUBJECTS[0] else 8)
            outcome = "pass" if passed else "model_failure"
            self.journal.append("provisional", attempt_id=c["attempt_id"], outcome=outcome, decode_tps=20)
            self.journal.append("sponsor", attempt_id=c["attempt_id"], outcome=outcome,
                                sponsor="synthetic", rationale="test-only")
        result = summary(self.journal.read())
        for family in ("P", "C"):
            self.assertEqual(result["comparisons"][family]["final_tiers"], [[SUBJECTS[0]], [SUBJECTS[1]]])
            self.assertFalse(result["stats"][family][CONTROLS[0]]["complete"])
        # Sponsor override invalidates the cell, removes it from totals/spread.
        self.journal.append("sponsor", attempt_id=cells[0]["attempt_id"], outcome="test_fault",
                            sponsor="synthetic", rationale="checker evidence invalidated")
        result = summary(self.journal.read())
        self.assertIsNone(result["comparisons"]["P"]["final_tiers"])
        self.assertEqual(result["stats"]["P"][SUBJECTS[0]]["totals"], [9, 10, 10])
        self.assertEqual(result["stats"]["P"][SUBJECTS[0]]["valid_cells"], 47)

    def test_viewer_never_repairs_or_creates_journal(self):
        missing = self.root / "absent.jsonl"
        self.assertEqual(read_events(missing), [])
        self.assertFalse(missing.exists())
        self.journal.append("custom", data="safe")
        with self.journal.path.open("ab") as handle:
            handle.write(b"partial")
        before = self.journal.path.read_bytes()
        with self.assertRaises(JournalError):
            read_events(self.journal.path)
        self.assertEqual(self.journal.path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
