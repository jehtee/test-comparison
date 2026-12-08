"""Direct-host, no-tools SSE probes. Never derive speed from agent jobs."""
import argparse
import json
import math
import os
from pathlib import Path
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


PROMPT = (
    "Write a detailed numbered description of an imaginary garden, plants, paths, "
    "and seasons. Produce at least 512 output tokens (aim for 700 tokens). "
    "Keep writing until that length is reached. Do not call tools or emit tool calls."
)


def request_body(model):
    return {"model": model, "messages": [{"role": "user", "content": PROMPT}],
            "max_tokens": 768, "stream": True,
            "stream_options": {"include_usage": True}}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def collect_sse(response, root, clock=time.monotonic):
    """Retain wire bytes and per-line receive timestamps, including invalid SSE."""
    first = last = None
    chunks = 0
    usage = None
    done = False
    finishes = []
    faults = []
    data = []

    def event(stamp):
        nonlocal first, last, chunks, usage, done
        if not data:
            return
        payload = b"\n".join(data).decode("utf-8")
        if done:
            faults.append("event_after_done")
            return
        if payload == "[DONE]":
            done = True
            return
        value = json.loads(payload)
        if not isinstance(value, dict) or value.get("error"):
            raise ValueError("invalid SSE object")
        if value.get("usage") is not None:
            if usage is not None and usage != value["usage"]:
                faults.append("conflicting_usage")
            usage = value["usage"]
        choices = value.get("choices", [])
        if not isinstance(choices, list) or len(choices) > 1:
            raise ValueError("expected single completion")
        meaningful = False
        previously_finished = bool(finishes)
        for choice in choices:
            delta = choice.get("delta", {})
            if delta.get("tool_calls") or delta.get("function_call"):
                faults.append("unexpected_tool_delta")
            meaningful = meaningful or any(
                isinstance(delta.get(key), str) and bool(delta[key])
                for key in ("content", "reasoning_content", "reasoning"))
            if choice.get("finish_reason") is not None:
                finishes.append(choice["finish_reason"])
        if meaningful:
            if previously_finished:
                faults.append("content_after_finish")
            first = stamp if first is None else first
            last = stamp
            chunks += 1

    def received_lines():
        pending = b''
        with (root / 'response-stream.bin').open('wb', buffering=0) as received:
            while True:
                data = response.read1(65536)
                if not data:
                    if pending:
                        yield pending
                    return
                received.write(data)  # Liveness includes partial SSE frames.
                pending += data
                while b'\n' in pending:
                    line, pending = pending.split(b'\n', 1)
                    yield line + b'\n'

    lines = iter(received_lines())
    with (root / "response.sse").open("wb") as raw, (root / "timing.jsonl").open("w") as timing:
        offset = 0
        try:
            while True:
                line = next(lines, b'')
                stamp = clock()
                if not math.isfinite(stamp):
                    raise ValueError("nonfinite clock")
                if not line:
                    break
                raw.write(line)
                raw.flush()
                timing.write(json.dumps({"offset": offset, "bytes": len(line),
                                         "monotonic": stamp}) + "\n")
                timing.flush()
                offset += len(line)
                stripped = line.rstrip(b"\r\n")
                if not stripped:
                    try:
                        event(stamp)
                    except (ValueError, TypeError, AttributeError, UnicodeError) as exc:
                        faults.append("stream_error:" + type(exc).__name__)
                    data.clear()
                elif stripped.startswith(b"data:"):
                    data.append(stripped[5:].removeprefix(b" "))
            if data:
                faults.append("unterminated_sse_event")
        except Exception as exc:
            # Exception text may include a URL, header or credential: retain only type.
            faults.append("stream_error:" + type(exc).__name__)
    return finish_sample(root, usage, first, last, chunks, done, finishes, faults)


def finish_sample(root, usage, first, last, chunks, done, finishes, faults):
    tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
    valid = isinstance(usage, dict) and all(
        type(usage.get(key)) is int and usage[key] >= 0
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"))
    if not valid:
        faults.append("missing_usage" if usage is None else "invalid_usage")
    elif usage["total_tokens"] != usage["prompt_tokens"] + tokens:
        faults.append("inconsistent_usage")
    if type(tokens) is not int or not 1 <= tokens <= 768:
        faults.append("invalid_completion_tokens")
    elif tokens < 512:
        faults.append("short_completion")
    if chunks < 2:
        faults.append("insufficient_meaningful_chunks")
    seconds = last - first if first is not None and last is not None else None
    if seconds is None or not math.isfinite(seconds) or seconds <= 0:
        faults.append("invalid_decode_interval")
    if not done:
        faults.append("missing_done")
    if len(finishes) != 1 or finishes[0] not in ("stop", "length"):
        faults.append("invalid_finish_reason")
    sample: dict = dict(tokens=tokens, usage=usage, first=first, last=last,
                  meaningful_chunks=chunks, decode_seconds=seconds, done=done,
                  finishes=finishes, faults=list(dict.fromkeys(faults)),
                  tokens_per_second=None, rate_numerator=None,
                  speed_source="direct_host_sse")
    if not faults:
        assert isinstance(tokens, int) and seconds is not None
        sample.update(tokens_per_second=(tokens - 1) / seconds,
                      rate_numerator=tokens - 1)
    write_json(root / "usage.json", usage)
    write_json(root / "sample.json", sample)
    return sample


def probe(runtime, model, root, opener=urlopen, clock=time.monotonic):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=False)
    body = request_body(model)
    write_json(root / "request.json", body)
    # Never put headers or credentials in any evidence or exception report.
    try:
        base = runtime["base_url"].rstrip("/")
        parts = urlsplit(base)
        if parts.scheme not in ("http", "https") or not parts.hostname or any(
                (parts.username, parts.password, parts.query, parts.fragment)):
            raise ValueError("invalid provider endpoint")
        request = Request(base + "/chat/completions", data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json", "Accept": "text/event-stream",
                                   "Authorization": "Bearer " + runtime["api_key"]}, method="POST")
        with opener(request, timeout=120) as response:
            return collect_sse(response, root, clock)
    except Exception as exc:
        (root / "response.sse").touch(exist_ok=True)
        (root / "timing.jsonl").touch(exist_ok=True)
        return finish_sample(root, None, None, None, 0, False, [],
                             ["request_error:" + type(exc).__name__])


def run_probes(runtime, model, root, **kwargs):
    """Exactly three independent requests; caller owns eligibility decisions."""
    return [probe(runtime, model, Path(root) / f"probe-{index}", **kwargs)
            for index in range(1, 4)]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("config", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text())
    root = args.config.resolve().parent
    from hermes_cli.runtime_provider import resolve_runtime_provider
    try:
        runtime = resolve_runtime_provider(requested="adlerbot", target_model=config["model"])
    except Exception:
        raise RuntimeError("Adlerbot provider resolution failed (details suppressed)") from None
    if runtime.get("source") != "custom_provider:adlerbot":
        raise RuntimeError("Provider identity was not adlerbot")
    from comparison.qwen4_shim import route
    runtime = route(runtime, config['model'])
    # Resolve against the established provider before creating the isolated home.
    home = root / "probe-hermes-home"
    home.mkdir(exist_ok=True)
    os.environ["HERMES_HOME"] = str(home)
    os.environ["HERMES_IGNORE_USER_CONFIG"] = "1"
    samples = run_probes(runtime, config["model"], root)
    write_json(root / "probe-samples.json", samples)


if __name__ == "__main__":
    main()
