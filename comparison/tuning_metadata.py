"""Read-only metadata/retained-telemetry to executable tuning manifest.

No engine switch, inference request, or subject launch occurs in discovery.
"""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import re
import subprocess

from comparison.tuning import (ARTIFACTS, ELIGIBLE, REPO, candidates,
                               checked_manifest, dump, external, fingerprint, prepare_trial)


def measured_baselines(events):
    """Conservative observed request spans, TTFT, token gaps, and tool spans."""
    samples = {phase: [] for phase in ('request', 'prefill', 'decode', 'tool')}
    requests, streams, tools = {}, {}, {}
    def add(phase, elapsed):
        if elapsed > 0:
            samples[phase].append(elapsed)
    for event in events:
        kind, now = event['kind'], event['monotonic']
        index = event.get('index')
        if kind == 'request':
            requests[index] = now
            streams[index] = []
        elif kind == 'stream':
            choices = event.get('chunk', {}).get('choices', [])
            if any(any(c.get('delta', {}).get(k) for k in
                       ('content', 'reasoning_content', 'reasoning', 'tool_calls')) for c in choices):
                streams.setdefault(index, []).append(now)
        elif kind == 'completion' and event.get('complete') and index in requests:
            add('request', now - requests[index])
            ticks = streams.get(index, [])
            if ticks:
                add('prefill', ticks[0] - requests[index])
                for a, b in zip(ticks, ticks[1:]):
                    add('decode', b - a)
        elif kind == 'tool_start':
            tools[event['name']] = now
        elif kind == 'tool_end' and event['name'] in tools:
            add('tool', now - tools.pop(event['name']))
    return samples


def source(path):
    path = Path(path)
    sidecar = Path(str(path) + '.source.json')
    return {**(json.loads(sidecar.read_text()) if sidecar.exists() else {}),
            'path': str(path), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def override(values):
    standard = {'temperature', 'top_p', 'presence_penalty', 'frequency_penalty', 'reasoning_effort'}
    result = {k: v for k, v in values.items() if k in standard}
    extra = {k: v for k, v in values.items() if k not in standard}
    if extra:
        result['extra_body'] = extra
    return {'request_overrides': result}


def route(metadata, events, telemetry_source, runtime_options, fit_bytes):
    """Published order is retained; aliases are de-duplicated before coverage."""
    options, sources = {}, {}
    def axis(name, values, origin, supported=True, reason=None):
        options[name] = []
        sources[name] = []
        for value in values:
            if value not in options[name]:
                options[name].append(value)
                sources[name].append({'value': value, 'source': origin,
                                      'supported': supported, 'reason': reason})
    is_ollama = 'show' in metadata
    config = metadata.get('config', {})
    show = metadata.get('show', {})
    generation = metadata.get('generation', {})
    context_source = metadata['sources']['show' if is_ollama else 'config']
    maxima = ([v for k, v in show.get('model_info', {}).items() if k.endswith('.context_length')]
              if is_ollama else [config.get('max_position_embeddings'),
                                    config.get('text_config', {}).get('max_position_embeddings')])
    maximum = next((v for v in maxima if type(v) is int and v > 0), None)
    # UTF-8 bytes bound input tokens without loading weights/tokenizers. Add the
    # recorded gate's complete request (template/tool overhead) and fourfold
    # completed output headroom. This is a conservative fit, not an exact
    # tokenizer-derived minimum; retain the calculation for sponsor review.
    request_bytes = max((len(json.dumps(e['request']).encode()) for e in events
                         if e['kind'] == 'request'), default=0)
    output = max((e.get('tokens', 0) for e in events
                  if e['kind'] == 'completion' and e.get('complete')), default=0)
    fit = fit_bytes + request_bytes + 4 * output
    if maximum and fit <= maximum and 'context_length' in runtime_options.get('config_parameters', []):
        axis('context', [{'context_length': fit}, {'context_length': maximum}],
             {'metadata': context_source, 'telemetry': telemetry_source,
              'fit': {'large_public_utf8_bytes': fit_bytes, 'gate_request_bytes': request_bytes,
                      'generation_headroom': 4 * output, 'method': 'conservative byte/token bound'}})
    else:
        axis('context', [{}], context_source, False, 'no published/runnable context fit')
    thinking_source = metadata['sources']['show' if is_ollama else 'template']
    modes = []
    if is_ollama:
        thinking = show.get('thinking', {})
        for value in thinking.get('values', []):
            effort = ('none' if value is False else thinking.get('default') if value is True else value)
            if effort:
                modes.append(override({'reasoning_effort': effort}))
    else:
        template = metadata.get('template', '')
        if 'enable_thinking' in template:
            modes.append(override({'reasoning_effort': 'none',
                                   'chat_template_kwargs': {'enable_thinking': False}}))
            match = re.search(r"not in\s*\(([^)]+)\)", template)
            efforts = re.findall(r"'([^']+)'", match.group(1)) if match else []
            for effort in efforts or [None]:
                kwargs = {'enable_thinking': True}
                if effort:
                    kwargs['reasoning_effort'] = effort
                modes.append(override({'reasoning_effort': effort, 'chat_template_kwargs': kwargs}))
    axis('thinking', modes or [{}], thinking_source, bool(modes),
         None if modes else 'no published selectable template modes')
    keys = ('temperature', 'top_k', 'top_p', 'min_p', 'presence_penalty', 'repeat_penalty')
    if is_ollama:
        parameters = dict(re.findall(r'^\s*(\w+)\s+([-+\d.eE]+)\s*$', show.get('parameters', ''), re.M))
        sampling = {k: float(parameters[k]) for k in keys if k in parameters}
        for key in ('top_k',):
            if key in sampling:
                sampling[key] = int(sampling[key])
    else:
        sampling = {k: generation[k] for k in keys if k in generation}
    sampling_source = metadata['sources']['show' if is_ollama else 'generation']
    axis('sampling', [override({'temperature': 0}), override(sampling)] if 'temperature' in sampling else [{}],
         sampling_source, 'temperature' in sampling,
         None if 'temperature' in sampling else 'no published sampling recommendation; engine default only')
    runtime_source = {'file': 'comparison/runtime.py', 'options': runtime_options}
    axis('session', [{}], runtime_source, False, 'fixed Hermes default; no extra search axis')
    axis('subagents', [{}], runtime_source, False, runtime_options['subagents']['reason'])
    selected = candidates(options)
    from comparison.runtime import checked_tuning_kwargs
    probes = {}
    for setup in selected:
        wire = copy.deepcopy(checked_tuning_kwargs(setup, runtime_options).get('request_overrides', {}))
        wire.update(wire.pop('extra_body', {}))
        probes[fingerprint(setup)] = wire
    return {'hard_limit': None, 'options': options, 'sources': sources,
            'setup_count': len(selected), 'probe_overrides': probes,
            'baselines': measured_baselines(events), 'baseline_source': telemetry_source,
            'baseline_method': 'request span; TTFT; meaningful stream gaps; matched tool spans'}


def read_metadata(directory):
    directory = Path(directory)
    if (directory / 'show.json').exists():
        path = directory / 'show.json'
        return {'show': json.loads(path.read_text()), 'sources': {'show': source(path)}}
    names = {'config': 'config.json', 'generation': 'generation_config.json',
             'template': 'chat_template.jinja'}
    data: dict = {'sources': {}}
    for key, filename in names.items():
        path = directory / filename
        data[key] = path.read_text() if key == 'template' else json.loads(path.read_text())
        data['sources'][key] = source(path)
    return data


def large_cell_bound(root):
    """Retain exact public starting snapshots, not hidden checker/reference text."""
    evidence = []
    for cell in ('planning-large', 'coding-large'):
        for holdout in (False, True):
            path = root / (cell + ('-holdout' if holdout else '-search'))
            prepare_trial(path, ELIGIBLE[0], cell, {}, holdout)
            config = json.loads((path / 'config.json').read_text())
            public = list((path / 'start').rglob('*'))
            files = [source(p) for p in public if p.is_file()]
            size = sum(p.stat().st_size for p in public if p.is_file()) + len(config['prompt'].encode())
            evidence.append({'cell': cell, 'holdout': holdout, 'bytes': size, 'files': files})
    dump(root / 'fit-evidence.json', evidence)
    return max(row['bytes'] for row in evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata', type=Path, required=True)
    parser.add_argument('--artifacts', type=Path, required=True)
    args = parser.parse_args()
    root = external(args.artifacts)
    root.mkdir(parents=True, exist_ok=False)
    options = json.loads(subprocess.check_output(
        [str(REPO / 'bin/hermes-runtime'), 'comparison.runtime', '--describe-options'], text=True))
    fit_root = external(args.metadata) / ('fit-' + root.name)
    fit_root.mkdir()
    fit_bytes = large_cell_bound(fit_root)
    gate = ARTIFACTS / 'initial-gate-20261128T112302Z-direct'
    paths = [gate / n / 'events.jsonl' for n in ('01', '03', '05', '07', '09')]
    paths.append(ARTIFACTS / 'flash-ollama-20261129T031236Z/subject/events.jsonl')
    routes = {}
    for i, (model, path) in enumerate(zip(ELIGIBLE, paths)):
        events = [json.loads(line) for line in path.read_text().splitlines()]
        routes[model] = route(read_metadata(args.metadata / str(i)), events, source(path), options, fit_bytes)
    manifest_path = root / 'manifest.json'
    dump(manifest_path, {'routes': routes, 'fit_evidence': source(fit_root / 'fit-evidence.json')})
    validated = checked_manifest(manifest_path, options)
    dump(manifest_path, validated)
    print(json.dumps({'manifest': str(manifest_path), 'counts': {
        model: r['setup_count'] for model, r in validated['routes'].items()}}, indent=2))


if __name__ == '__main__':
    main()
