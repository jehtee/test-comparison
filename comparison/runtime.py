"""Real Hermes SDK worker; launched only through bin/hermes-runtime.

Trusted controller stays outside subject permissions. Only registered workspace
brokers are exposed. Submitted processes run through the isolation boundary.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")


class GenerationCeiling(BaseException):
    pass


def tuning_options(agent_class):
    """Discover explicit constructor controls, never treating **kwargs as support."""
    import inspect
    signature = inspect.signature(agent_class)
    names = ('context_length', 'reasoning_config', 'temperature', 'top_p',
             'max_iterations', 'max_tokens', 'request_overrides')
    supported = [name for name in names if name in signature.parameters]
    defaults = {name: signature.parameters[name].default for name in supported
                if signature.parameters[name].default is not inspect.Parameter.empty}
    return {'agent_parameters': supported, 'defaults': defaults,
            'config_parameters': ['context_length'],
            'subagents': {'supported': False, 'reason': 'registered broker surface excludes delegation'},
            'concurrency': 1, 'request_parameters': ['max_tokens']}


def tuning_kwargs(setup, agent_class):
    return checked_tuning_kwargs(setup, tuning_options(agent_class))


def checked_tuning_kwargs(setup, options):
    """Merge only disjoint request leaves, not overlapping constructor controls."""
    supported = options['agent_parameters']
    merged = {}
    if setup.get('subagents') != {}:
        raise RuntimeError('subagents unsupported within isolated broker surface')
    for dimension in ('context', 'thinking', 'sampling', 'session'):
        values = setup[dimension]
        if not isinstance(values, dict):
            raise RuntimeError('unsupported or conflicting tuning constructor option')
        if dimension == 'context' and set(values) == {'context_length'}:
            value = values['context_length']
            if ('context_length' not in options.get('config_parameters', []) or
                    type(value) is not int or value <= 0):
                raise RuntimeError('unsupported context pin')
            continue
        if set(values) - set(supported):
            raise RuntimeError('unsupported or conflicting tuning constructor option')
        for key, value in values.items():
            if key == 'request_overrides' and key in merged:
                merge_request(merged[key], value)
            elif key in merged:
                raise RuntimeError('unsupported or conflicting tuning constructor option')
            else:
                import copy
                merged[key] = copy.deepcopy(value)
    return merged


def merge_request(target, values):
    if not isinstance(values, dict):
        raise RuntimeError('request overrides must be dictionaries')
    for key, value in values.items():
        if key not in target:
            import copy
            target[key] = copy.deepcopy(value)
        elif isinstance(target[key], dict) and isinstance(value, dict):
            merge_request(target[key], value)
        else:
            raise RuntimeError('conflicting request override: ' + key)


def pin_context(agent, setup):
    """Use Hermes's existing context pin and compressor, never a guessed wire key."""
    value = setup.get('context', {}).get('context_length')
    if value is not None:
        from agent.agent_init import set_config_context_length
        set_config_context_length(agent, value)
        compressor = agent.context_compressor
        compressor.update_model(agent.model, value, base_url=agent.base_url,
                                api_key=agent.api_key, provider=agent.provider,
                                api_mode=agent.api_mode)


class Recorder:
    def __init__(self, root, generation_ceiling=None, request_limit=None):
        self.root = root
        if request_limit is not None and (type(request_limit) is not int or request_limit <= 0):
            raise RuntimeError('request generation limit must be a positive discovered integer')
        self.request_limit = request_limit
        self.generation_ceiling = generation_ceiling
        self.lock = threading.Lock()
        self.request_lock = threading.Lock()
        self.counter = 0
        self.samples = []

    def request_budget(self, kwargs):
        if self.generation_ceiling is None:
            return kwargs
        used = 0
        for sample in self.samples:
            tokens = (sample.get('usage') or {}).get('completion_tokens')
            if type(tokens) is not int or tokens < 0:
                tokens = sample.get('tokens') or sample.get('chunks', 0)
            used += tokens
        remaining = self.generation_ceiling - used
        if remaining <= 0:
            raise GenerationCeiling('aggregate tuning generation ceiling')
        kwargs = dict(kwargs)
        key = 'max_completion_tokens' if kwargs.get('max_completion_tokens') is not None else 'max_tokens'
        limits = [remaining]
        if self.request_limit is not None:
            limits.append(self.request_limit)
        if type(kwargs.get(key)) is int and kwargs[key] > 0:
            limits.append(kwargs[key])
        kwargs[key] = min(limits)
        if key == 'max_completion_tokens':
            kwargs.pop('max_tokens', None)
        return kwargs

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

        def create(client, *args, **kwargs):
            if not recorder.request_lock.acquire(blocking=False):
                raise RuntimeError('recorder requires one sequential inference request')
            try:
                kwargs = recorder.request_budget(kwargs)
                recorder.counter += 1
                index = recorder.counter
                recorder.event("request", index=index, request=kwargs)
                start = time.monotonic()
                response = original(client, *args, **kwargs)
                if not kwargs.get("stream"):
                    raw = response.model_dump()
                    recorder.event("response", index=index, response=raw)
                    sample = dict(index=index, usage=raw.get("usage"), complete=True,
                                  request_start=start)
                    recorder.samples.append(sample)
                    recorder.event("completion", **sample)
                    dump(recorder.root / "samples.json", recorder.samples)
                    recorder.request_lock.release()
                    return response
                wire = getattr(response, 'response', None)
                if wire is not None:
                    original_raw = wire.iter_raw
                    def iter_raw(chunk_size=None):
                        for data in original_raw(chunk_size):
                            # Includes partial SSE frames and keepalives before SDK parsing.
                            if data:
                                with (recorder.root / 'response-stream.bin').open('ab') as stream:
                                    stream.write(data)
                            yield data
                    wire.iter_raw = iter_raw
                return MeasuredStream(response, recorder, index, start,
                                      release=recorder.request_lock.release)
            except BaseException:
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
        chunks = 0
        streamed_tokens = 0
        usage = None
        finishes = []
        complete = False
        try:
            for chunk in self.stream:
                raw = chunk.model_dump()
                self.recorder.event("stream", index=self.index, chunk=raw)
                chunks += 1
                if any(any(choice.get('delta', {}).get(key) for key in
                           ('content', 'reasoning_content', 'reasoning', 'tool_calls'))
                       for choice in raw.get('choices', [])):
                    streamed_tokens += 1
                    if (self.recorder.generation_ceiling is not None and
                            sum(s.get('tokens') or 0 for s in self.recorder.samples) +
                            streamed_tokens >= self.recorder.generation_ceiling):
                        raise GenerationCeiling('aggregate tuning generation ceiling')
                for choice in raw.get("choices", []):
                    if choice.get("finish_reason"):
                        finishes.append(choice["finish_reason"])
                if raw.get("usage") is not None:
                    usage = raw["usage"]
                    self.recorder.event("usage", index=self.index, usage=usage)
                yield chunk
            complete = True
        finally:
            try:
                tokens = (usage or {}).get('completion_tokens')
                source = 'aggregate' if type(tokens) is int and tokens >= 0 else 'streamed'
                sample = dict(index=self.index, tokens=tokens if source == 'aggregate' else streamed_tokens,
                              usage_source=source, streamed_tokens=streamed_tokens,
                              chunks=chunks, complete=complete, usage=usage,
                              finishes=finishes, request_start=self.start)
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
        self.lock = threading.RLock()
        self.batches = json.loads(workspace.read("fixture.json"))["batches"] if config["family"] == "gate" else []
        self.cell_end = None
        if config['family'] in ('P', 'C'):
            from comparison.runner import CellEnd, grade_submission
            self.submitted = workspace.path / ('ledger.py' if config['family'] == 'C' else 'plan.json')
            self.cell_end = CellEnd(lambda: grade_submission(recorder.root, config, self.submitted),
                                    self.diagnose, recorder.event)

    def diagnose(self, action):
        """Check infrastructure first; only restore protected inputs, never outputs."""
        import hashlib
        from comparison.gates import telemetry, controller
        from comparison.isolation import TestFault, _read_at
        checks, faults = {}, []
        try:
            if self.config.get('control'):
                from comparison.controls import subscription_health
                if not subscription_health(self.config):
                    raise RuntimeError('subscription route unavailable')
            else:
                telemetry(self.recorder.root, 'repetition-health', self.config['model'])
            checks['engine'] = 'healthy'
        except Exception as exc:
            if self.config.get('control'):
                return dict(fault=True, repaired=False, error=str(exc))
            faults.append('engine: ' + str(exc))
            engine = 'ollama' if self.config['model'] in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx') else 'mlx'
            try:
                controller(self.recorder.root, 'repetition-repair', 'switch', '--engine', engine, self.config['model'])
                telemetry(self.recorder.root, 'repetition-health-repaired', self.config['model'])
                checks['engine'] = 'repaired'
            except Exception as repair:
                return dict(fault=True, repaired=False, faults=faults, error=str(repair))
        checks['tool_result'] = action['result']
        try:
            # Safe reads reject links and verify the immutable source snapshot.
            for name, expected in self.workspace._protected.items():
                data, _ = _read_at(self.workspace.start, name)
                if hashlib.sha256(data).hexdigest() != expected:
                    raise TestFault('protected source snapshot changed: ' + name)
                target = self.workspace.path / name
                current, mode = _read_at(self.workspace.path, name) if target.exists() else (None, None)
                if current != data or mode != 0o400:
                    faults.append('protected material: ' + name)
                    if target.is_symlink() or (target.exists() and target.stat().st_nlink != 1):
                        raise TestFault('unsafe protected target')
                    if target.exists():
                        target.chmod(0o600)
                    target.write_bytes(data)
                    target.chmod(0o400)
            self.workspace.hashes()
            checks['workspace'] = 'verified'
            checks['protected_materials'] = 'verified'
        except Exception as exc:
            return dict(fault=True, repaired=False, faults=faults, checks=checks, error=str(exc))
        return dict(fault=bool(faults), repaired=bool(faults), faults=faults, checks=checks)

    def call(self, name, args):
        with self.lock:
            return self._call(name, args)

    def _call(self, name, args):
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
        after = self.workspace.hashes()
        self.recorder.event("tool_end", name=name, arguments=args, result=result,
                            before=before, after=after, stage=self.stage)
        if self.cell_end is not None:
            filename = self.submitted.name
            self.cell_end.submission(after.get(filename))
            result = self.cell_end.tool(name, args, result, before != after)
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
    parser.add_argument("config", type=Path, nargs='?')
    parser.add_argument('--describe-options', action='store_true')
    args = parser.parse_args()
    if args.describe_options:
        from run_agent import AIAgent
        print(json.dumps(tuning_options(AIAgent), sort_keys=True))
        return
    if args.config is None:
        parser.error('config required unless --describe-options')
    config = json.loads(args.config.read_text())
    from comparison.runner import CellFinished, cell_evidence, RUNAWAY_BACKSTOP, grade_submission
    if config.get('family') in ('P', 'C') and not config.get('control'):
        config['generation_ceiling'] = RUNAWAY_BACKSTOP
    root = args.config.resolve().parent
    recorder = Recorder(root, config.get('generation_ceiling'), config.get('generation_request_limit'))
    agent = None
    broker = None
    workspace = None
    try:
        # Resolve the explicitly requested provider, not the default or a fallback.
        from hermes_cli.runtime_provider import resolve_runtime_provider
        requested = config.get('provider', 'adlerbot')
        runtime = resolve_runtime_provider(requested=requested, target_model=config["model"])
        if requested == 'adlerbot' and runtime.get("source") != "custom_provider:adlerbot":
            raise RuntimeError("Provider identity was not adlerbot")
        if requested == 'adlerbot':
            from comparison.qwen4_shim import route
            runtime = route(runtime, config['model'])
        if config.get('control'):
            from comparison.controls import validate_subscription
            validate_subscription(runtime, config)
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
        overrides = tuning_kwargs(config['tuning_setup'], AIAgent) if 'tuning_setup' in config else {}
        recorder.event('tuning_options', discovered=tuning_options(AIAgent), applied=overrides)
        recorder.instrument()
        if runtime['api_mode'] == 'codex_responses':
            from comparison.controls import instrument_responses
            instrument_responses(recorder, config)
        agent = AIAgent(**overrides, model=config["model"], provider=runtime["provider"],
                        requested_provider=requested, api_key=runtime["api_key"],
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
        pin_context(agent, config.get('tuning_setup', {}))
        if agent.valid_tool_names != allowed:
            raise RuntimeError(f"Unexpected tool surface: {sorted(agent.valid_tool_names)}")
        agent._persist_disabled = True
        recorder.event("configuration", tools=sorted(allowed), model=agent.model,
                       sampling=config.get('tuning_setup', {}).get('sampling', 'unmodified Hermes/engine defaults'),
                       token_cap=config.get('generation_ceiling', 'per-request parameters; no override'),
                       workspace=str(workspace.path), input_hashes=workspace.hashes(),
                       hermes_python=sys.executable,
                       context_length=config.get('tuning_setup', {}).get('context', {}).get('context_length'))
        if config.get("dry_run"):
            dump(root / "worker-result.json", {"status": "dry_run", "tools": sorted(allowed)})
            return
        result = agent.run_conversation(config["prompt"])
        # A final answer can consume the remaining budget without another request.
        recorder.request_budget({})
        dump(root / "conversation.json", result)
        workspace.collect(root / "collected")
        dump(root / "worker-result.json", {"status": "completed", "gate_stages": broker.stage,
             "samples": recorder.samples, "hashes": workspace.hashes(),
             "session_completion_tokens": agent.session_completion_tokens,
             "iteration_limit": agent.iteration >= agent.max_iterations if hasattr(agent, "iteration") else False})
        recorder.event("finished", gate_stages=broker.stage)
    except CellFinished as finished:
        if workspace is not None:
            workspace.collect(root / 'collected')
        evidence = cell_evidence(root, {'phase': 'tool'}, finished.reason, finished.grading)
        dump(root / 'cell-end.json', dict(outcome=finished.grading['status'], **evidence))
        dump(root / 'worker-result.json', dict(status='completed', reason=finished.reason,
             grading=finished.grading, samples=recorder.samples, evidence=evidence))
        recorder.event('cell_finished', **evidence)
    except GenerationCeiling as exc:
        recorder.event('generation_ceiling', error=str(exc))
        grading = (grade_submission(root, config, broker.submitted) if broker is not None
                   else dict(status='model_failure', submission_exists=False))
        evidence = cell_evidence(root, {'phase': 'decode'}, 'runaway_backstop', grading)
        if workspace is not None:
            workspace.collect(root / 'collected')
        dump(root / 'cell-end.json', dict(outcome='model_failure', **evidence))
        dump(root / 'worker-result.json', dict(status='completed', reason='runaway_backstop',
             grading=dict(status='model_failure', reason='runaway_backstop'),
             samples=recorder.samples, evidence=evidence))
        recorder.event('cell_finished', **evidence)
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
