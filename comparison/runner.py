"""Durable local orchestration primitives. No model calls or automatic adjudication."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import time
import uuid


SUBJECTS = (
    "TensorFold/Laguna-S-2.1-MLX-4bit",
    "mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit",
    "mlx-community/Qwen3.8-27B-4bit", "qwen3.8-flash-next:125b-mlx",
    "mlx-community/gemma-4-31b-it-4bit",
    "inkling-2-mini")
CONTROLS = ("claude-sonnet-5-5", "gpt-6.1-terra")
CONTROL_ROUTES = {
    "claude-sonnet-5-5": "claude-subscription",
    "gpt-6.1-terra": "openai-codex",
}
OUTCOMES = {"pass", "model_failure", "test_fault", "excluded"}
PHASES = ("queued", "loading", "ready", "running", "grading", "provisional", "final")


class JournalError(RuntimeError):
    pass


def _encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Journal:
    """Hash-chained JSONL, flock serialization, fsync, torn-tail preservation.

    Only an unterminated final record is recoverable; any complete bad record
    fails closed. Hashes detect damage, not a malicious journal administrator.
    """
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _load(self, handle):
        handle.seek(0)
        raw = handle.read()
        if raw and not raw.endswith(b"\n"):
            end = raw.rfind(b"\n") + 1
            tail = self.path.with_name(self.path.name + ".torn-" + uuid.uuid4().hex)
            with tail.open("xb") as saved:
                saved.write(raw[end:])
                saved.flush()
                os.fsync(saved.fileno())
            handle.seek(end)
            handle.truncate()
            handle.flush()
            os.fsync(handle.fileno())
            _sync_dir(self.path.parent)
            raw = raw[:end]
        events, previous = [], "0" * 64
        for line in raw.splitlines():
            try:
                event = json.loads(line)
                digest = event.pop("hash")
                if (event["seq"] != len(events) + 1 or event["prev"] != previous
                        or hashlib.sha256(_encoded(event)).hexdigest() != digest
                        or not isinstance(event["kind"], str)
                        or not isinstance(event["data"], dict)):
                    raise ValueError("chain mismatch")
                event["hash"] = digest
                previous = digest
                events.append(event)
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                raise JournalError("journal integrity failure") from exc
        return events

    def _open(self):
        handle = self.path.open("a+b")
        fcntl.flock(handle, fcntl.LOCK_EX)
        _sync_dir(self.path.parent)
        return handle

    def read(self):
        with self._open() as handle:
            return self._load(handle)

    def append(self, kind, **data):
        if not isinstance(kind, str) or not kind:
            raise ValueError("kind must be nonempty text")
        with self._open() as handle:
            events = self._load(handle)
            event = dict(seq=len(events) + 1, prev=events[-1]["hash"] if events else "0" * 64,
                         timestamp=time.time(), time=time.monotonic(), kind=kind, data=data)
            event["hash"] = hashlib.sha256(_encoded(event)).hexdigest()
            handle.seek(0, os.SEEK_END)
            handle.write(_encoded(event) + b"\n")
            handle.flush()
            os.fsync(handle.fileno())
        callback = getattr(self, 'on_change', None)
        if callback is not None:
            callback(event)
        return event


def queue_cells(round_id, setups, routes, controls=CONTROLS, *, subjects=SUBJECTS,
                levels=range(1, 17), replicates=range(1, 4)):
    """No eligibility filtering: exclusions must be explicit journal records."""
    cells = []
    for model in (*subjects, *controls):
        for replicate in replicates:
            for family in ("P", "C"):
                for level in levels:
                    cell_id = f"{round_id}:{model}:{family}{level}:{replicate}"
                    cells.append(dict(cell_id=cell_id, attempt_id=cell_id + ":1",
                                      round=round_id, model=model, family=family,
                                      level=level, replicate=replicate,
                                      setup_hash=setups.get(model, 'default-untuned') if model in controls else setups[model],
                                      route=CONTROL_ROUTES.get(model, routes.get(model)),
                                      control=model in controls, seed=None, retry=0))
    return cells


def project(events):
    state = {"cells": {}, "attempts": {}, "paused": {}, "models": {}, "notices": {}}
    for event in events:
        d, kind = event["data"], event["kind"]
        if kind == "queue":
            for cell in d["cells"]:
                if cell["cell_id"] in state["cells"]:
                    raise JournalError("duplicate queue cell")
                current = dict(cell, state="queued", attempts=[cell["attempt_id"]])
                state["cells"][cell["cell_id"]] = current
                state["attempts"][cell["attempt_id"]] = dict(current)
        elif kind in ("transition", "provisional", "sponsor", "progress", "evidence"):
            attempt = state["attempts"][d["attempt_id"]]
            if kind == "transition":
                attempt["state"] = d["state"]
            elif kind in ("provisional", "sponsor"):
                attempt.update(outcome=d["outcome"], state="final" if kind == "sponsor" else "provisional")
                attempt["adjudication" if kind == "sponsor" else "provisional"] = d
            else:
                attempt[kind] = d
            attempt["updated"] = event["timestamp"]
            cell = state["cells"][attempt["cell_id"]]
            if cell["attempt_id"] == d["attempt_id"]:
                cell.update({k: v for k, v in attempt.items() if k != "attempts"})
        elif kind == "retry":
            cell = state["cells"][d["cell_id"]]
            cell.update(attempt_id=d["attempt_id"], state="queued", retry=cell["retry"] + 1)
            for key in ("outcome", "provisional", "adjudication", "progress", "evidence", "updated"):
                cell.pop(key, None)
            cell["attempts"].append(d["attempt_id"])
            state["attempts"][d["attempt_id"]] = dict(cell)
        elif kind == "route_pause":
            state["paused"][d["route"]] = d
        elif kind == "route_resume":
            state["paused"].pop(d["route"], None)
        elif kind == "model":
            state["models"].setdefault(d["model"], {}).update(d)
        elif kind == "notice":
            state["notices"][d["id"]] = dict(d, confirmed=False)
        elif kind == "delivery":
            state["notices"][d["id"]].update(d)
    return state


class Runner:
    def __init__(self, journal):
        self.journal = journal

    def state(self):
        return project(self.journal.read())

    def enqueue(self, cells):
        if self.state()["cells"]:
            raise ValueError("queue already initialized")
        self.journal.append("queue", cells=cells)

    def next(self):
        state = self.state()
        # Never overlap local actors, including a process surviving a crash.
        if any(c["state"] in PHASES[1:5] for c in state["cells"].values()):
            return None
        return next((c for c in state["cells"].values()
                     if c["state"] == "queued" and c["route"] not in state["paused"]), None)

    def transition(self, attempt_id, state):
        attempt = self.state()["attempts"][attempt_id]
        old = attempt["state"]
        if old not in PHASES[:5] or PHASES.index(state) != PHASES.index(old) + 1:
            raise ValueError(f"invalid transition {old} -> {state}")
        if state == "provisional":
            raise ValueError("use outcome()")
        self.journal.append("transition", attempt_id=attempt_id, state=state)

    def outcome(self, attempt_id, outcome, **evidence):
        if outcome not in OUTCOMES:
            raise ValueError("unknown outcome")
        if self.state()["attempts"][attempt_id]["state"] not in PHASES[:5]:
            raise ValueError("attempt already ended")
        self.journal.append("provisional", attempt_id=attempt_id, outcome=outcome, **evidence)

    def adjudicate(self, attempt_id, outcome, sponsor, rationale):
        if outcome not in OUTCOMES or not sponsor or not rationale:
            raise ValueError("sponsor identity and rationale required")
        if self.state()["attempts"][attempt_id]["state"] not in ("provisional", "final"):
            raise ValueError("no provisional outcome")
        self.journal.append("sponsor", attempt_id=attempt_id, outcome=outcome,
                            sponsor=sponsor, rationale=rationale)

    def retry(self, cell_id, authorization):
        cell = self.state()["cells"][cell_id]
        if cell["state"] != "final" or cell.get("outcome") != "test_fault" or not authorization:
            raise ValueError("repair retry requires reviewed test fault and authorization")
        attempt_id = cell_id + ":" + str(cell["retry"] + 2)
        self.journal.append("retry", cell_id=cell_id, attempt_id=attempt_id,
                            authorization=authorization)
        return attempt_id

    def retry_faults(self, execute):
        """After draining the queue, retry each provisional test fault once.

        execute receives the new cell and may record its own outcome; otherwise
        its returned status and evidence are recorded here. No sponsor ruling
        or tuning retry policy is changed.
        """
        cells = list(self.state()["cells"].values())
        if any(c["state"] in PHASES[:5] for c in cells):
            raise ValueError("fault retries require a drained queue")
        for cell in cells:
            if (cell["state"] != "provisional" or cell.get("outcome") != "test_fault"
                    or cell["retry"] != 0):
                continue
            attempt = cell["cell_id"] + ":2"
            self.journal.append("retry", cell_id=cell["cell_id"], attempt_id=attempt,
                                authorization="one end-of-round test-fault retry")
            try:
                result = execute(self.state()["cells"][cell["cell_id"]])
            except Exception as exc:
                result = dict(status="test_fault", reason=f"{type(exc).__name__}: {exc}")
            if self.state()["attempts"][attempt]["state"] in PHASES[:5]:
                result = dict(result)
                self.outcome(attempt, result.pop("status"), **result)

    def recover(self):
        for c in self.state()["cells"].values():
            if c["state"] in PHASES[1:5]:
                self.outcome(c["attempt_id"], "test_fault", reason="interrupted boundary; inspect actor before resume")
                self.journal.append("route_pause", route=c["route"], reason="recovery requires actor cleanup")


RUNAWAY_BACKSTOP = 300_000


class CellFinished(BaseException):
    """Private control signal: hidden grades never enter a tool response."""
    def __init__(self, reason, grading):
        self.reason, self.grading = reason, grading


class CellEnd:
    """Shared submission/repetition policy, used inside the trusted broker."""
    def __init__(self, grade, diagnose, event, repeats=4):
        self.grade, self.diagnose, self.event = grade, diagnose, event
        self.watch = Watchdog(None, loop_limit=repeats)
        self.previous = None
        self.recoveries = 0
        self.last_actions = []

    def submission(self, fingerprint):
        if fingerprint == self.previous:
            return
        self.previous = fingerprint
        grading = self.grade()
        self.event('submission_check', grading=grading)
        if grading['status'] == 'test_fault':
            raise CellFinished('checker_fault', grading)
        if grading['status'] == 'pass':
            raise CellFinished('pass_on_change', grading)
        # A changed answer is progress, even if it is not yet correct.
        self.watch.loops, self.watch.history, self.watch.last_tool = 0, [], None
        self.recoveries = 0

    def tool(self, name, args, result, changed):
        action = dict(name=name, arguments=args, result=result)
        self.last_actions = (self.last_actions + [action])[-8:]
        signature = hashlib.sha256(_encoded([name, args, result])).hexdigest()
        reason = self.watch.observe('tool', tool=dict(signature=signature,
                                   ok=True, changed=changed))
        if reason != 'repetition':
            return result
        diagnosis = self.diagnose(action)
        self.event('repetition_diagnosis', action=action, diagnosis=diagnosis,
                   recoveries=self.recoveries)
        self.watch.loops, self.watch.history, self.watch.last_tool = 0, [], None
        if diagnosis.get('fault'):
            self.event('test_fault_recovery', **diagnosis)
            if not diagnosis.get('repaired'):
                raise CellFinished('unrepaired_environment', dict(status='test_fault', diagnosis=diagnosis))
            return dict(result, runner_message='A test environment fault was repaired. Continue your work.')
        if self.recoveries == 3:
            raise CellFinished('failed_recoveries', dict(status='model_failure',
                               recoveries=3, last_actions=self.last_actions))
        self.recoveries += 1
        message = ('You are repeating ' + json.dumps([name, args], ensure_ascii=False) +
                   ' without progress and keep getting ' + json.dumps(result, ensure_ascii=False) +
                   '. Change your approach and continue. The runner has checked the environment.')
        self.event('recovery_message', recovery=self.recoveries, message=message)
        return dict(result, runner_message=message)


def grading_reason(graded):
    """One report/summary reason policy for every stage and task family."""
    failed = graded.get('failed_tests') or graded.get('violations')
    if failed:
        return 'failed checks: ' + ', '.join(map(str, failed))
    reason = graded.get('reason') or graded.get('error')
    if reason and reason != 'hidden checks passed':
        return str(reason)
    if graded.get('status', graded.get('class')) == 'pass':
        return 'hidden checks passed'
    return 'failed check: submission_completion'


def grading_summary(graded):
    return dict(graded, reason=grading_reason(graded))


def grade_tuning_submission(root, fixture, submitted):
    """Retain named disjoint checks, using the same graders as tuning."""
    import tempfile
    from comparison.tuning import check_plan, grade_code
    submitted = Path(submitted)
    failed = []
    if not submitted.is_file():
        failed = ['submission_exists']
    elif fixture['cell'].startswith('planning'):
        try:
            answer = json.loads(submitted.read_text())
        except (ValueError, UnicodeError):
            answer = None
        if not check_plan(fixture, answer):
            if (type(answer) is not dict or set(answer) != {'chain'} or
                    type(answer['chain']) is not list or
                    not all(type(x) is str for x in answer['chain'])):
                failed = ['chain_schema']
            else:
                chain = answer['chain']
                tiles = {e['tile']: e for e in fixture['tiles']}
                if len(chain) != len(tiles) or set(chain) != set(tiles):
                    failed = ['chain_tile_coverage']
                else:
                    vertex = fixture['origin']
                    for name in chain:
                        if tiles[name]['left'] != vertex:
                            failed.append('chain_adjacency:' + name)
                        vertex = tiles[name]['right']
                    if vertex != fixture['terminal']:
                        failed.append('chain_terminal')
    else:
        with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as temp:
            check = Path(temp) / 'check'
            if not grade_code(submitted.read_text(), fixture, check):
                details = json.loads((check / 'check.json').read_text())
                (Path(root) / 'tuning-check.json').write_text(json.dumps(details, indent=2) + '\n')
                if details['timeout']:
                    failed = ['render_checker_timeout']
                elif details['returncode']:
                    failed = ['render_execution']
                elif not isinstance(details['actual'], list):
                    failed = ['render_output_schema']
                else:
                    actual = details['actual']
                    failed = [f'render_case_{i}' for i, expected in enumerate(details['expected'])
                              if i >= len(actual) or actual[i] != expected]
                    if len(actual) != len(details['expected']):
                        failed.append('render_case_count')
    return grading_summary(dict(status='model_failure' if failed else 'pass',
                                failed_tests=failed, submission_exists=submitted.is_file()))


def grade_submission(root, config, submitted):
    """Check a private immutable copy, never a live actor workspace."""
    import tempfile
    from comparison.isolation import _read_at, TestFault
    root, submitted = Path(root), Path(submitted)
    with tempfile.TemporaryDirectory(dir=os.environ['TMPDIR']) as temp:
        snapshot = Path(temp) / submitted.name
        try:
            data, _ = _read_at(submitted.parent, submitted.name)
            snapshot.write_bytes(data)
            snapshot.chmod(0o400)
        except FileNotFoundError:
            pass
        except TestFault as exc:
            return dict(status='test_fault', submission_exists=True, reason=str(exc))
        return _grade_snapshot(root, config, snapshot)


def _grade_snapshot(root, config, submitted):
    from comparison import coding, planning
    root, submitted = Path(root), Path(submitted)
    if (root / 'hidden-fixture.json').exists():
        fixture = json.loads((root / 'hidden-fixture.json').read_text())
        return grade_tuning_submission(root, fixture, submitted)
    if config['family'] == 'P':
        graded = planning.evaluate(json.loads((root / 'fixture.json').read_text()), submitted)
    else:
        exposure = json.loads((root / 'exposure.json').read_text())
        graded = coding.grade(submitted, exposure['level'], root / 'bundle')
        graded['status'] = graded.pop('class')
    return grading_summary(dict(graded, submission_exists=submitted.is_file()))


class Watchdog:
    """One fixed liveness window, independent of route and phase."""
    def __init__(self, generation_ceiling, loop_limit=4, clock=time.monotonic, window=300):
        if window <= 0 or (generation_ceiling is not None and generation_ceiling <= 0) or loop_limit < 2:
            raise ValueError("invalid watchdog policy")
        self.window = window
        self.ceiling, self.limit, self.clock = generation_ceiling, loop_limit, clock
        self.previous, self.last_tool = {}, None
        self.changed, self.loops, self.history = clock(), 0, []

    def observe(self, phase, counters=None, tool=None, worker_progress=False):
        now, counters = self.clock(), counters or {}
        # Phase changes, heartbeats and token estimates are not liveness.
        keys = ("stream_bytes",)
        advanced = any(counters.get(k, 0) != self.previous.get(k, 0) for k in keys)
        if advanced or worker_progress:
            self.changed = now
        self.previous = {k: counters.get(k, 0) for k in keys}
        if tool is not None:
            # Adapter calls once per COMPLETED tool. signature must normalize args;
            # changed=True only on verified artifact/check/state improvement.
            signature = tool["signature"]
            bad = not tool.get("changed", False) or not tool.get("ok", False)
            if bad:
                self.loops = self.loops + 1 if signature == self.last_tool else 1
                self.last_tool = signature
                self.history = (self.history + [signature])[-8 * self.limit:]
                for width in range(1, 9):
                    if (len(self.history) >= width * self.limit and
                            self.history[-width:] * self.limit == self.history[-width * self.limit:]):
                        self.loops = self.limit
            else:
                self.loops, self.last_tool, self.history = 0, None, []
        if self.loops >= self.limit:
            return "repetition"
        if now - self.changed >= self.window:
            return "inactivity"
        return None


def cancel_tree(process, grace=0.15):
    """Kill a new-session actor's group AND still-parented detached descendants."""
    listing = subprocess.run(["/bin/ps", "-axo", "pid=,ppid="], capture_output=True,
                             text=True, check=True).stdout
    pairs = [tuple(map(int, line.split())) for line in listing.splitlines() if line.strip()]
    pids = {process.pid}
    while True:
        expanded = pids | {pid for pid, parent in pairs if parent in pids}
        if expanded == pids:
            break
        pids = expanded
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        except PermissionError:
            # Some host sandboxes prohibit group signals but allow owned PIDs.
            # The explicitly enumerated tree below must still terminate.
            pass
        for pid in sorted(pids, reverse=True):
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
        if sig == signal.SIGTERM:
            time.sleep(grace)
    process.wait(timeout=5)


def cell_evidence(root, sample, reason, grading=None):
    """Retain timeout/failure context including unfinished-request token estimates."""
    actions, completions, streamed, repetitions = [], {}, {}, []
    path = Path(root) / 'events.jsonl'
    if path.exists():
        with path.open() as handle:
            for line in handle:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                kind = row.get('kind')
                if kind == 'tool_end':
                    actions = (actions + [row])[-8:]
                elif kind == 'completion':
                    count = (row.get('usage') or {}).get('completion_tokens')
                    completions[row['index']] = count if type(count) is int else row.get('tokens', 0)
                elif kind == 'stream':
                    index = row['index']
                    streamed[index] = streamed.get(index, 0) + 1
                elif kind in ('repetition_diagnosis', 'recovery_message', 'test_fault_recovery'):
                    repetitions.append(row)
    tokens = sum(completions.get(i, streamed.get(i, 0)) for i in completions.keys() | streamed.keys())
    return dict(reason=reason, phase=sample.get('phase', 'unknown'), tokens_used=tokens,
                usage_source='aggregate' if not streamed.keys() - completions.keys() else 'streamed_partial',
                last_actions=actions, repetitions=repetitions,
                submission_exists=(grading or {}).get('submission_exists', False), check=grading)


def monitor_process(command, cwd, logfile, runner, attempt_id, watchdog, progress,
                    route_health, notifier=None, poll=0.02, env=None):
    """Monitor an already-authorized argv (C code MUST use sandbox_command).

    progress() returns {phase,counters,tool?}; tool is a NEW completion only.
    route_health(route) returns True/False/None. Unknown blame stays pending.
    Returns {outcome, reason, returncode} on every terminal path. A normal
    exit's pass means the worker completed; the adapter must still grade it.
    Never wrap trusted Hermes in sandbox_command. Adapter owns launch allowlist.
    """
    attempt = runner.state()["attempts"][attempt_id]
    root = Path(logfile).parent
    config_path = root / 'config.json'
    config = json.loads(config_path.read_text()) if config_path.exists() else {}
    cell_policy = config.get('family') in ('P', 'C')
    backstop = config.get('generation_ceiling', RUNAWAY_BACKSTOP) if config.get('control') else RUNAWAY_BACKSTOP
    runner.journal.append("watchdog_policy", attempt_id=attempt_id,
                          window=watchdog.window, runaway_backstop=backstop)
    workspace = root / 'workspaces'
    def mtimes():
        result = {}
        for path in workspace.rglob('*'):
            try:
                if path.is_file():
                    result[str(path)] = path.stat().st_mtime_ns
            except FileNotFoundError:
                pass  # Tools may atomically replace/delete files during a poll.
        return result
    previous_mtimes = mtimes()
    with open(logfile, "ab", buffering=0) as output:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT,
                                   start_new_session=True, close_fds=True)
        runner.journal.append("actor", attempt_id=attempt_id, pid=process.pid,
                              logfile=str(logfile))
        previous_cpu, previous_size = 0.0, os.fstat(output.fileno()).st_size
        started = time.monotonic()
        try:
            while process.poll() is None:
                poll_started = time.monotonic()
                sample = progress()
                listing = subprocess.run(["/bin/ps", "-axo", "pid=,ppid=,time="],
                                         capture_output=True, text=True, check=True).stdout
                processes = {}
                for line in listing.splitlines():
                    pid, parent, elapsed = line.split()
                    parts = elapsed.split(":")
                    cpu = sum(float(value) * 60 ** index
                              for index, value in enumerate(reversed(parts)))
                    processes[int(pid)] = (int(parent), cpu)
                pids = {process.pid}
                while True:
                    expanded = pids | {pid for pid, (parent, _) in processes.items()
                                       if parent in pids}
                    if expanded == pids:
                        break
                    pids = expanded
                cpu = sum(processes[pid][1] for pid in pids if pid in processes)
                size = os.fstat(output.fileno()).st_size
                current_mtimes = mtimes()
                observed = dict(sample)
                if cell_policy:
                    # The synchronous broker diagnoses every completed tool, without
                    # polling latency or a second independent repetition counter.
                    observed.pop('tool', None)
                reason = watchdog.observe(**observed, worker_progress=(
                    cpu != previous_cpu or size != previous_size or current_mtimes != previous_mtimes))
                if cell_policy and sample.get('counters', {}).get('generated_tokens', 0) >= backstop:
                    reason = 'runaway_backstop'
                previous_cpu, previous_size, previous_mtimes = cpu, size, current_mtimes
                runner.journal.append("progress", attempt_id=attempt_id, **sample)
                if reason:
                    runner.journal.append('watchdog_stop', attempt_id=attempt_id, reason=reason,
                                          idle_seconds=watchdog.clock() - watchdog.changed)
                    cancel_tree(process)
                    if cell_policy:
                        candidates = list(workspace.glob('workspace-*'))
                        submitted = (candidates[0] if len(candidates) == 1 else root / 'missing') / (
                            'ledger.py' if config['family'] == 'C' else 'plan.json')
                        grading = grade_submission(root, config, submitted)
                        evidence = cell_evidence(root, sample, reason, grading)
                        outcome = 'model_failure' if reason == 'runaway_backstop' else 'test_fault'
                        result = dict(outcome=outcome, returncode=process.returncode, **evidence)
                        (root / 'cell-end.json').write_text(json.dumps(result, indent=2) + '\n')
                        (root / 'worker-result.json').write_text(json.dumps(dict(
                            status='completed', reason=reason, grading=grading, evidence=evidence)) + '\n')
                        runner.outcome(attempt_id, outcome, **evidence)
                        return result
                    try:
                        healthy = route_health(attempt["route"])
                    except Exception as exc:
                        healthy = None
                        runner.journal.append("health_error", attempt_id=attempt_id, error=str(exc))
                    outcome = "test_fault"
                    runner.outcome(attempt_id, outcome, reason=reason, route_healthy=healthy,
                                   logfile=str(logfile), censored=False)
                    if notifier:
                        notifier.send("fault/stall", attempt_id=attempt_id, reason=reason)
                    return {"outcome": outcome, "reason": reason, "returncode": process.returncode}
                time.sleep(max(0, min(poll - (time.monotonic() - poll_started),
                                      watchdog.window - (watchdog.clock() - watchdog.changed))))
            # Also clean surviving children on normal actor exit.
            cancel_tree(process, grace=0)
            return {"outcome": "pass" if process.returncode == 0 else "test_fault",
                    "reason": "normal_exit" if process.returncode == 0 else "worker_exit",
                    "returncode": process.returncode}
        except BaseException:
            cancel_tree(process)
            raise


class LocalSink:
    """A durable LOCAL confirmation, explicitly not owner-channel delivery."""
    def __init__(self, path):
        self.journal = Journal(path)

    def deliver(self, notice):
        previous = [e for e in self.journal.read()
                    if e["data"].get("id") == notice["id"]]
        event = previous[-1] if previous else self.journal.append("received", **notice)
        # Read back the exact target before acknowledging any side effect.
        if event not in self.journal.read():
            raise JournalError("local receipt verification failed")
        return {"confirmed": True, "channel": "local-only", "receipt": event["hash"]}


class Notifier:
    """Restart-safe at-least-once delivery; channels must deduplicate by notice id."""
    def __init__(self, journal, channel=None):
        self.journal, self.channel = journal, channel

    def send(self, notice_kind, **payload):
        notice_id = uuid.uuid4().hex
        self.journal.append("notice", id=notice_id, notice_kind=notice_kind, payload=payload)
        self.retry()
        return notice_id

    def retry(self, max_attempts=3):
        for notice in project(self.journal.read())["notices"].values():
            if notice["confirmed"]:
                continue
            for _ in range(max_attempts):
                try:
                    if self.channel is None:
                        raise RuntimeError("owner channel unconfigured")
                    receipt = self.channel.deliver({k: notice[k] for k in ("id", "notice_kind", "payload")})
                    if receipt.get("confirmed") is not True or not receipt.get("receipt"):
                        raise RuntimeError("channel supplied no delivery confirmation")
                    self.journal.append("delivery", id=notice["id"], **receipt)
                    break
                except Exception as exc:
                    self.journal.append("delivery", id=notice["id"], confirmed=False, error=str(exc))
