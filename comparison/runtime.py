"""Real Hermes SDK worker; launched only through bin/hermes-runtime.

Trusted controller stays outside subject permissions. Only registered workspace
brokers are exposed. Submitted processes run through the isolation boundary.
"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")


ENGINE_STAMP = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) - \w+ - (.*)$')
PREFILL = re.compile(r'^Prompt processing progress: (\d+)/(\d+)$')
CACHE = re.compile(r'^Prompt Cache: \d+ sequences\b')


def engine_records(text):
    records = []
    for number, line in enumerate(text.splitlines(), 1):
        match = ENGINE_STAMP.match(line)
        if match:
            records.append((number, datetime.strptime(match[1], '%Y-%m-%d %H:%M:%S,%f'),
                            match[1], match[2]))
    return records


def engine_decode_timing(text, boundary):
    """Accept exactly one fresh sequential prefill/generation, never an old pair.

    The watermark comes from a snapshot before this request (or the preceding
    response's snapshot). Host-local naive datetimes are compared only to other
    host timestamps: no client/host clock or timezone conversion is involved.
    """
    if boundary is None:
        raise ValueError('no pre-request engine-log watermark')
    all_records = engine_records(text)
    if any(right[1] < left[1] for left, right in zip(all_records, all_records[1:])):
        raise ValueError('engine timestamps are not chronological')
    records = [row for row in all_records if row[1] > boundary]
    prefill = cache = None
    for number, stamp, rendered, message in records:
        progress = PREFILL.match(message)
        if progress:
            if cache is not None or (prefill is not None and progress[1] != progress[2]):
                raise ValueError('multiple or overlapping requests in engine log')
            if progress[1] == progress[2] and int(progress[1]) > 0:
                if prefill is not None:
                    raise ValueError('multiple completed prefills in engine log')
                prefill = (number, stamp, rendered, int(progress[1]))
        elif CACHE.match(message):
            if prefill is None or cache is not None:
                raise ValueError('unassociated or multiple generation completions')
            cache = (number, stamp, rendered)
    if prefill is None or cache is None:
        raise ValueError('latest request has no complete prefill/generation pair')
    # MLX emits HTTP 200 when opening a stream, not when generation ends.
    # A subsequent HTTP line (even before its prefill) means attribution is no
    # longer sequential. Do not silently choose a convenient older complete pair.
    boundary_line = max((row[0] for row in all_records if row[1] <= boundary), default=0)
    requests = [number for number, line in enumerate(text.splitlines(), 1)
                if number > boundary_line and '"POST /v1/chat/completions HTTP/' in line]
    if len(requests) != 1 or requests[0] >= prefill[0]:
        raise ValueError('engine log does not contain exactly one associated HTTP request')
    seconds = (cache[1] - prefill[1]).total_seconds()
    if seconds <= 0:
        raise ValueError('nonpositive engine decode interval')
    return dict(decode_seconds=seconds, prefill_line=prefill[0], cache_line=cache[0],
                prefill_finished=prefill[2], generation_finished=cache[2],
                prefill_tokens=prefill[3], watermark=boundary.isoformat(),
                association='one sequential request after pre-request watermark')


def has_complete_tool_arguments(delta):
    # JSON-complete arguments in a single delta prove this is not a first-token
    # boundary. Also handle legacy function_call deltas; never infer token counts
    # from argument length. Fragmented arguments remain ordinary stream deltas.
    calls = delta.get('tool_calls') or []
    functions = [call.get('function') or {} for call in calls]
    if delta.get('function_call'):
        functions.append(delta['function_call'])
    for function in functions:
        arguments = function.get('arguments')
        if not arguments:
            continue
        if not isinstance(arguments, str):
            return True
        try:
            json.loads(arguments)
        except (ValueError, TypeError):
            continue
        return True
    return False


class Recorder:
    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.request_lock = threading.Lock()
        self.counter = 0
        self.samples = []
        self.engine_boundary = None
        self.engine_boundary_index = None
        self.capture_engine = False

    def engine_snapshot(self, index):
        # Only trusted runtime instrumentation invokes this. Unit-test streams
        # never contact the host unless instrument() is explicitly installed.
        from comparison.gates import CONTROLLER
        path = self.root / f'engine-log-{index}.txt'
        try:
            result = subprocess.run([*CONTROLLER, 'log', '--lines', '200'],
                                    text=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, timeout=30, close_fds=True)
            path.write_text(result.stdout)
            if result.returncode:
                raise ValueError(f'inferctl log exited {result.returncode}')
            return result.stdout, dict(path=path.name,
                sha256=hashlib.sha256(result.stdout.encode()).hexdigest())
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            # Missing telemetry is not a model error or a guessed speed.
            if not path.exists():
                path.write_text(str(exc) + '\n')
            return None, dict(path=path.name, error=str(exc))

    def capture_timing(self, index, tokens):
        if not self.capture_engine:
            return None, {'error': 'engine capture not enabled'}
        text, evidence = self.engine_snapshot(index)
        timing = None
        boundary = self.engine_boundary
        previous = self.engine_boundary_index
        self.engine_boundary = None
        self.engine_boundary_index = index
        if text is not None:
            try:
                records = engine_records(text)
                if records:
                    self.engine_boundary = max(row[1] for row in records)
                if previous != index - 1:
                    raise ValueError('nonsequential response index')
                timing = engine_decode_timing(text, boundary)
                timing.update(evidence, source='mlx_engine_log', request_index=index,
                              baseline_path=f'engine-log-{previous if previous else "before"}.txt',
                              completion_tokens=tokens, rate_numerator=tokens)
            except ValueError as exc:
                evidence['error'] = str(exc)
        return timing, evidence

    def event(self, kind, **data):
        record = {"kind": kind, "monotonic": time.monotonic(),
                  "time": time.time(), **data}
        with self.lock, (self.root / "events.jsonl").open("a") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
            handle.flush()
        return record

    def instrument(self):
        from openai.resources.chat.completions import Completions
        original = Completions.create
        recorder = self

        self.capture_engine = True

        def create(client, *args, **kwargs):
            if not recorder.request_lock.acquire(blocking=False):
                raise RuntimeError('engine timing requires one sequential inference request')
            try:
                if recorder.counter == 0:
                    text, evidence = recorder.engine_snapshot('before')
                    try:
                        records = engine_records(text or '')
                        recorder.engine_boundary = max((row[1] for row in records), default=None)
                    except ValueError as exc:
                        recorder.engine_boundary = None
                        evidence['error'] = str(exc)
                    recorder.engine_boundary_index = 0
                    recorder.event('engine_log_baseline', **evidence)
                recorder.counter += 1
                index = recorder.counter
                recorder.event("request", index=index, request=kwargs)
                start = time.monotonic()
                response = original(client, *args, **kwargs)
                if not kwargs.get("stream"):
                    recorder.event("response", index=index, response=response.model_dump())
                    recorder.capture_timing(index, getattr(getattr(response, 'usage', None),
                                                          'completion_tokens', None))
                    recorder.request_lock.release()
                    return response
                return MeasuredStream(response, recorder, index, start,
                                      release=recorder.request_lock.release)
            except BaseException:
                recorder.engine_boundary = None
                recorder.request_lock.release()
                raise
        Completions.create = create


class MeasuredStream:
    def __init__(self, stream, recorder, index, start, release=None):
        self.stream, self.recorder = stream, recorder
        self.index, self.start = index, start
        self.release = release

    def __getattr__(self, name):
        return getattr(self.stream, name)

    def __iter__(self):
        first = last = None
        chunks = 0
        usage = None
        finishes = []
        buffered = False
        complete = False
        try:
            for chunk in self.stream:
                now = time.monotonic()
                raw = chunk.model_dump()
                self.recorder.event("stream", index=self.index, chunk=raw)
                for choice in raw.get("choices", []):
                    delta = choice.get("delta", {})
                    if any(delta.get(k) for k in ("content", "reasoning_content", "reasoning", "tool_calls", "function_call")):
                        if first is None:
                            buffered = has_complete_tool_arguments(delta)
                        first = now if first is None else first
                        last = now
                        chunks += 1
                    if choice.get("finish_reason"):
                        finishes.append(choice["finish_reason"])
                if raw.get("usage"):
                    usage = raw["usage"]
                yield chunk
            complete = True
        finally:
            try:
                tokens = (usage or {}).get("completion_tokens")
                stream_seconds = last - first if first is not None and last is not None else None
                engine, evidence = (self.recorder.capture_timing(self.index, tokens) if complete
                                    else (None, {'error': 'stream did not complete'}))
                if not complete:
                    self.recorder.engine_boundary = None
                seconds = numerator = source = None
                if complete and buffered and engine is not None:
                    seconds = engine['decode_seconds']
                    numerator = tokens
                    source = 'mlx_engine_log'
                elif complete and not buffered and stream_seconds and stream_seconds > 0:
                    seconds = stream_seconds
                    numerator = tokens - 1 if isinstance(tokens, int) and not isinstance(tokens, bool) else None
                    source = 'stream_first_to_last'
                valid_tokens = isinstance(tokens, int) and not isinstance(tokens, bool) and tokens > 0
                rate = numerator / seconds if valid_tokens and numerator and seconds else None
                sample = dict(index=self.index, tokens=tokens, first=first, last=last,
                              decode_seconds=seconds, meaningful_chunks=chunks,
                              stream_seconds=stream_seconds, buffered_tool_arguments=buffered,
                              complete=complete, speed_source=source if rate is not None else None,
                              rate_numerator=numerator, engine_timing=engine,
                              engine_log=evidence, usage=usage, finishes=finishes,
                              request_start=self.start, tokens_per_second=rate)
                self.recorder.samples.append(sample)
                self.recorder.event("completion", **sample)
                dump(self.recorder.root / "samples.json", self.recorder.samples)
            finally:
                if self.release is not None:
                    self.release()


class Broker:
    def __init__(self, workspace, config, recorder):
        self.workspace, self.config, self.recorder = workspace, config, recorder
        self.stage = 0
        self.lock = threading.Lock()
        self.batches = json.loads(workspace.read("fixture.json"))["batches"] if config["family"] == "gate" else []

    def call(self, name, args):
        from comparison.isolation import TestFault
        before = self.workspace.hashes()
        try:
            if name == "bench_read":
                if self.batches:
                    if self.stage >= len(self.batches):
                        return {"done": True}
                    result = {"stage": self.stage, "values": self.batches[self.stage],
                              "instruction": "Reverse this array and write {stage,values} to plan.json."}
                else:
                    result = {"text": self.workspace.read(args["path"])}
            elif name == "bench_write":
                text = args["text"]
                if self.batches:
                    value = json.loads(text)
                    expected = {"stage": self.stage, "values": self.batches[self.stage][::-1]}
                    if value != expected:
                        raise ValueError("incorrect transformation or stage; reread current fixture")
                    self.workspace.write("plan.json", text)
                    dump(self.recorder.root / f"gate-output-{self.stage}.json", value)
                    self.workspace.collect(self.recorder.root / f"collection-{self.stage}")
                    self.stage += 1
                    result = {"written": True, "completed": self.stage,
                              "next": self.stage if self.stage < len(self.batches) else None,
                              "instruction": "Read next fixture using bench_read." if self.stage < len(self.batches) else "All three artifacts accepted. Finish."}
                else:
                    self.workspace.write(args["path"], text)
                    result = {"written": True}
            elif name == "bench_run" and self.config["family"] == "C":
                result = self.run_public()
            else:
                raise ValueError("tool is not available")
        except (KeyError, IndexError, ValueError, TestFault) as exc:
            result = {"error": str(exc), "rejected": True}
        self.recorder.event("tool_end", name=name, arguments=args, result=result,
                            before=before, after=self.workspace.hashes(), stage=self.stage)
        return result

    def run_public(self):
        import subprocess
        from comparison.isolation import sandbox_command
        from comparison.runner import cancel_tree
        command = sandbox_command([
            str(Path(sys.executable).resolve()), "-I", "-S", "-B", "-c",
            "import runpy,sys; sys.path.insert(0,'.'); "
            "runpy.run_path('test_public.py', run_name='__main__')"],
            self.workspace, readonly=[Path(sys.base_prefix)])
        env = {"PATH": "/usr/bin:/bin", "HOME": str(self.workspace.path),
               "TMPDIR": str(self.workspace.path), "PYTHONDONTWRITEBYTECODE": "1"}
        # Public test workloads, not total task time, have bounded phase budgets.
        process = subprocess.Popen(command, cwd=self.workspace.path, env=env,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)
        try:
            output, _ = process.communicate(timeout=120)
            return {"returncode": process.returncode, "output": output.decode(errors="replace")[:16000]}
        except subprocess.TimeoutExpired:
            return {"error": "public-check workload did not terminate", "timeout": True}
        finally:
            cancel_tree(process, grace=0)


def register_brokers(broker, family):
    from tools.registry import registry
    specs = [("bench_read", "Read a public task input. Gate: fetch current transformation fixture.",
              {"path": {"type": "string"}}, [] if family == "gate" else ["path"]),
             ("bench_write", "Write declarative plan.json (P/gate) or ledger.py (C). Gate: one stage per call.",
              {"path": {"type": "string"}, "text": {"type": "string"}}, ["text"] if family == "gate" else ["path", "text"])]
    if family == "C":
        specs.append(("bench_run", "Execute the public tests inside the task sandbox.", {}, []))
    for name, description, properties, required in specs:
        schema = {"name": name, "description": description,
                  "parameters": {"type": "object", "properties": properties,
                                 "required": required, "additionalProperties": False}}
        def handler(args, _name=name, **kwargs):
            with broker.lock:
                broker.recorder.event("tool_start", name=_name, args=args)
                return json.dumps(broker.call(_name, args))
        registry.register(name, "comparison", schema, handler)
    return {item[0] for item in specs}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    root = args.config.resolve().parent
    recorder = Recorder(root)
    agent = None
    try:
        # Resolve the explicitly requested provider, not the default or a fallback.
        from hermes_cli.runtime_provider import resolve_runtime_provider
        runtime = resolve_runtime_provider(requested="adlerbot", target_model=config["model"])
        if runtime.get("source") != "custom_provider:adlerbot":
            raise RuntimeError("Provider identity was not adlerbot")
        recorder.event("provider", **{k: runtime.get(k) for k in ("provider", "source", "base_url", "api_mode")})
        home = root / "hermes-home"
        home.mkdir()
        # Workspace brokers must remain the entire callable surface, not deferred
        # behind a catalog that could advertise unrelated profile capabilities.
        (home / "config.yaml").write_text("tools:\n  tool_search:\n    enabled: 'off'\n")
        os.environ["HERMES_HOME"] = str(home)
        os.environ["HERMES_IGNORE_USER_CONFIG"] = "1"
        os.environ["HERMES_ENABLE_PROJECT_PLUGINS"] = "0"
        os.environ.pop("HERMES_PREFILL_MESSAGES_FILE", None)
        from comparison.isolation import Workspace
        workspace = Workspace(root / "workspaces", config["start"],
                              ["ledger.py"] if config["family"] == "C" else ["plan.json"])
        os.chdir(workspace.path)
        broker = Broker(workspace, config, recorder)
        allowed = register_brokers(broker, config["family"])
        from run_agent import AIAgent
        recorder.instrument()
        agent = AIAgent(model=config["model"], provider=runtime["provider"],
                        requested_provider="adlerbot", api_key=runtime["api_key"],
                        base_url=runtime["base_url"], api_mode=runtime["api_mode"],
                        enabled_toolsets=["comparison"],
                        quiet_mode=True, verbose_logging=False,
                        save_trajectories=False,
                        ephemeral_system_prompt="Use only the declared workspace tools. Complete the task, preserving all public inputs.",
                        skip_context_files=True, load_soul_identity=False,
                        skip_memory=True, skip_background_review=True,
                        checkpoints_enabled=False, session_db=None,
                        cwd=str(workspace.path),
                        tool_progress_callback=lambda *a, **k: recorder.event("progress", values=a, details=k),
                        reasoning_callback=lambda text: recorder.event("reasoning_progress", size=len(text)),
                        step_callback=lambda *a, **k: recorder.event("step", values=a, details=k))
        if agent.valid_tool_names != allowed:
            raise RuntimeError(f"Unexpected tool surface: {sorted(agent.valid_tool_names)}")
        agent._persist_disabled = True
        recorder.event("configuration", tools=sorted(allowed), model=agent.model,
                       sampling="unmodified Hermes/engine defaults", token_cap="per-request parameters; no override",
                       workspace=str(workspace.path), input_hashes=workspace.hashes(),
                       hermes_python=sys.executable, context_length=getattr(agent, "context_length", None))
        if config.get("dry_run"):
            dump(root / "worker-result.json", {"status": "dry_run", "tools": sorted(allowed)})
            return
        result = agent.run_conversation(config["prompt"])
        dump(root / "conversation.json", result)
        workspace.collect(root / "collected")
        dump(root / "worker-result.json", {"status": "completed", "gate_stages": broker.stage,
             "samples": recorder.samples, "hashes": workspace.hashes(),
             "session_completion_tokens": agent.session_completion_tokens,
             "iteration_limit": agent.iteration >= agent.max_iterations if hasattr(agent, "iteration") else False})
        recorder.event("finished", gate_stages=broker.stage)
    except BaseException as exc:
        import traceback
        recorder.event("worker_fault", error=str(exc), traceback=traceback.format_exc())
        dump(root / "worker-result.json", {"status": "test_fault", "error": str(exc),
                                          "traceback": traceback.format_exc()})
        raise
    finally:
        if agent is not None:
            agent.close()


if __name__ == "__main__":
    main()
