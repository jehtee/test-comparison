"""Model-selected shim lifecycle around the existing, disjoint tuning controller.

Run locally with nohup; this entry point never freezes setups or runs a pilot.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen

from comparison import tuning
from comparison.qwen4_shim import BASE_URL, MODEL, NUM_CTX, UPSTREAM
from comparison.runner import LocalSink, Notifier
from comparison.runtime import checked_tuning_kwargs

BASE = tuning.ARTIFACTS
ROOT = BASE / 'tuning-qwen4-shim-20261208'
PRIOR = BASE / 'tuning-qwen4-20261207/manifest.json'


def build_manifest(options):
    # Retain every non-thinking axis from the existing discovery/candidate space.
    axes = json.loads(PRIOR.read_text())['routes'][MODEL]['options']
    axes['thinking'] = [
        {'request_overrides': {'extra_body': {'think': level}}}
        for level in ((False, True, 'low', 'medium', 'high', 'xhigh', 'max')
                      if MODEL in ('inkling-2-mini', 'qwen3.8-flash-next:125b-mlx')
                      else (False, 'low', 'high', 'xhigh'))]
    setups = tuning.candidates(axes)
    assert all(type(s['context']['context_length']) is int and
               s['context']['context_length'] > 0 for s in setups)
    assert not any(tuning.thinking_with_greedy(s) for s in setups)
    probes = {}
    for setup in setups:
        wire = checked_tuning_kwargs(setup, options).get('request_overrides', {})
        # Raw probes construct HTTP JSON directly, unlike the OpenAI SDK.
        extra = wire.pop('extra_body', {})
        probes[tuning.fingerprint(setup)] = {**wire, **extra}
    route = dict(require_thinking=MODEL == 'qwen3.8-flash-next:125b-mlx',
                 hard_limit=None, options=axes, sources={
        axis: [dict(value=value, source=(str(Path(__file__).resolve()) if axis == 'thinking'
                                        else str(PRIOR))) for value in values]
        for axis, values in axes.items()}, probe_overrides=probes)
    return {'routes': {MODEL: route}}


class ShimTuning(tuning.Tuning):
    process = None
    active = None
    output = None

    def site(self, reason=None, complete=False):
        tuning.dump(self.root / 'progress.json', dict(reason=reason, complete=complete,
                                                     subjects=self.progress))
        from comparison.page import main as render
        render()

    def stop_shim(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None
        if self.output is not None:
            self.output.close()
            self.output = None
        self.active = None

    def ensure_shim(self, index, setup, phase):
        key = (index, phase)
        if self.active == key:
            if self.process is None or self.process.poll() is not None:
                raise RuntimeError('candidate shim exited')
            return
        self.stop_shim()
        # Never reuse or terminate a shim owned by a different process.
        with socket.socket() as probe:
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind(('127.0.0.1', 18084))
        level = setup['thinking']['request_overrides']['extra_body']['think']
        num_ctx = setup.get('context', {}).get('context_length', NUM_CTX)
        log = self.root / f'shim-{index}-{phase}.jsonl'
        self.output = (self.root / f'shim-{index}-{phase}.log').open('a')
        self.process = subprocess.Popen([
            sys.executable, '-m', 'comparison.qwen4_shim', '--model', getattr(self, 'model', MODEL), '--think',
            str(level).lower() if isinstance(level, bool) else level,
            '--num-ctx', str(num_ctx),
            '--log', str(log)], cwd=tuning.REPO, stdout=self.output, stderr=subprocess.STDOUT)
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError('shim failed during startup')
            try:
                urlopen(BASE_URL, timeout=1).close()
            except HTTPError as exc:
                if exc.code == 501:  # BaseHTTPRequestHandler has no GET; no inference.
                    self.active = key
                    tuning.dump(self.root / 'shim-live.json', dict(
                        candidate=index, phase=phase, pid=self.process.pid,
                        think=level, num_ctx=num_ctx, http_status=exc.code))
                    return
            except OSError:
                pass
            time.sleep(0.1)
        raise RuntimeError('shim did not become live')

    def record_context(self, index, setup, phase):
        with urlopen(UPSTREAM + '/api/ps', timeout=30) as response:
            ps = json.load(response)
        expected = setup.get('context', {}).get('context_length', NUM_CTX)
        model = getattr(self, 'model', MODEL)
        valid = any(m.get('model') in (model, model + ':latest') and
                    m.get('context_length') == expected for m in ps['models'])
        tuning.dump(self.root / f'ps-{index}-{phase}.json',
                    dict(candidate=index, phase=phase, num_ctx=expected, passed=valid, **ps))
        if not valid:
            raise tuning.TestFault('resident num_ctx differs from candidate')

    def trial(self, model, index, cell, setup, route, completed, holdout=False):
        phase = 'holdout' if holdout else 'tasks'
        self.ensure_shim(index, setup, phase)
        result = super().trial(model, index, cell, setup, route, completed, holdout)
        if MODEL == 'qwen3.8-flash-next:125b-mlx':
            self.record_context(index, setup, phase)
        return result

    def speed(self, model, index, setup, route):
        self.ensure_shim(index, setup, 'speed')
        result = super().speed(model, index, setup, route)
        if MODEL == 'qwen3.8-flash-next:125b-mlx':
            self.record_context(index, setup, 'speed')
        return result


def engagement(root, setups):
    totals = []
    for index, setup in enumerate(setups):
        path = root / f'shim-{index}-tasks.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
        level = setup['thinking']['request_overrides']['extra_body']['think']
        num_ctx = setup.get('context', {}).get('context_length', NUM_CTX)
        total = sum(row['thinking_chars'] for row in rows)
        valid = bool(rows) and all(row.get('think') == level
                                  and row.get('num_ctx') == num_ctx for row in rows)
        totals.append(dict(candidate=index, think=level, num_ctx=num_ctx,
                           thinking_chars=total, requests=len(rows),
                           passed=valid and (total > 0 if level is not False else total == 0)))
    return totals


def main():
    global MODEL, ROOT, PRIOR
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=(MODEL, 'inkling-2-mini', 'qwen3.8-flash-next:125b-mlx'), default=MODEL)
    args = parser.parse_args()
    MODEL = args.model
    if MODEL == 'inkling-2-mini':
        ROOT = BASE / 'tuning-inkling-shim-20261215'
        PRIOR = BASE / 'tuning-20261130T033740-streamed-usage/manifest.json'
    if MODEL == 'qwen3.8-flash-next:125b-mlx':
        ROOT = BASE / 'tuning-flash-shim-20261216'
        PRIOR = BASE / 'tuning-20261130T033740-streamed-usage/manifest.json'
    BASE.mkdir(parents=True, exist_ok=True)
    lock = (BASE / 'step4.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    ROOT.mkdir()  # A fresh run only; never overwrite evidence.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit('runner terminated'))
    tuning.dump(ROOT / 'started.json', dict(pid=os.getpid(), model=MODEL, pilot_started=False))
    options = json.loads(subprocess.check_output([
        str(tuning.REPO / 'bin/hermes-runtime'), 'comparison.runtime', '--describe-options'],
        cwd=tuning.REPO, text=True))
    tuning.dump(ROOT / 'runtime-options.json', options)
    tuning.dump(ROOT / 'manifest.json', build_manifest(options))
    manifest = tuning.checked_manifest(ROOT / 'manifest.json', options, (MODEL,))
    tuning.dump(ROOT / 'manifest.json', manifest)
    controller = ShimTuning(ROOT, manifest, subjects=(MODEL,))
    controller.notifier = Notifier(controller.journal, LocalSink(ROOT / 'local-notices.jsonl'))
    before = (tuning.REPO / 'results/setups.json').read_bytes()
    reason = None
    try:
        controller.run()
    except BaseException as exc:
        reason = type(exc).__name__ + ': ' + str(exc)
        controller.interrupted(reason)
    finally:
        controller.stop_shim()
        setups = tuning.candidates(manifest['routes'][MODEL]['options'])
        totals = engagement(ROOT, setups)
        tuning.dump(ROOT / 'thinking-totals.json', totals)
        selected = controller.frozen.get(MODEL, {})
        selected_ctx = selected.get('setup', {}).get('context', {}).get('context_length')
        try:
            with urlopen(UPSTREAM + '/api/ps', timeout=30) as response:
                ps = json.load(response)
            tuning.dump(ROOT / 'ps-after.json', ps)
            context_ok = any(m.get('model') in (MODEL, MODEL + ':latest') and
                             m.get('context_length') == selected_ctx
                             for m in ps['models'])
        except Exception as exc:
            context_ok = False
            reason = (reason or '') + '; api/ps: ' + str(exc)
        unchanged = before == (tuning.REPO / 'results/setups.json').read_bytes()
        if MODEL == 'qwen3.8-flash-next:125b-mlx':
            context_ok = context_ok and all(
                (ROOT / f'ps-{index}-tasks.json').exists() and
                json.loads((ROOT / f'ps-{index}-tasks.json').read_text())['passed']
                for index in range(len(setups)))
        selected = controller.frozen.get(MODEL, {})
        passed = (reason is None and selected.get('status') == 'frozen' and
                  len(controller.trials) == len(setups) * 4 + 4 and
                  not any(r['outcome'] == 'test_fault' for r in controller.trials) and
                  all(row['passed'] for row in totals) and context_ok and unchanged)
        controller.finalize(reason)
        tuning.dump(ROOT / 'finished.json', dict(passed=passed, reason=reason,
            setups_unchanged=unchanged, context_verified=context_ok,
            thinking_totals=totals, selected=selected, pilot_started=False))
        print(json.dumps(dict(passed=passed, evidence=str(ROOT), thinking_totals=totals)), flush=True)
        lock.close()
    if not passed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
