# Lessons from this test

What failed while building and running this test, why, and what works. Read this before ruling on or fixing a failure: if it's listed, apply what it says. **Every new kind of failure gets a line, whether it was fixed or not.** A failure that can't be fixed is still worth knowing about: it says what a model or engine can't do, and stops anyone spending time on it again. Replace a line when its understanding changes; don't keep superseded advice. The evidence is in `results/sponsor-ruling-*.md`.

## Model behaviours (not fixable by the test; know them)

- **Devstral-Small-2 sometimes writes a tool call as plain text.** Its first call parsed, but its second came out as `bench_write[ARGS]{...}` without the `[TOOL_CALLS]` marker, so the write never ran. That's a model failure: the same parser accepted its earlier call in the same job. Evidence the engine never exposes, such as raw pre-parser tokens, can't decide a ruling, so don't wait for it.
- **Mistral-Small-4 made well-formed tool calls but wrong transformations.** It reversed a 32-entry list wrong five times out of five: wrong lengths, and one wrong order. A model failure, traced end to end.
- **gpt-oss-120b's Harmony tool syntax isn't parsed by the host engine**; it arrives as plain text, so no tool runs. Not fixable without changing the host's serving. The owner removed gpt-oss from the test.
- **Qwen3.8-Flash-Next (model type qwen4_exp) won't load on MLX**; it runs on Ollama.
- **Ollama's inkling reasons in hidden form.** Usage counts the hidden tokens, but little of it streams. A generation-ceiling hit can therefore look unsupported by the streamed count; judge it by wall time at the model's measured tokens/s.
- **Thinking mode with greedy decoding (temperature 0) can loop without end.** Laguna (thinking on, temperature 0) wrote "Alright, I'm writing the code now" 249 times on clean coding level-1 material and never wrote code. With the same setup it had passed every tuning coding cell, and it passed C1 once in a check run. Model makers' guidance warns against this pairing. It's a setup fault, not a lack of ability: thinking-on setups use the model's recommended sampling (sponsor-ruling-greedy-thinking-20261130.md).
- **A model can have correct code on disk and still spend its whole budget checking it.** Qwen3.8-27B C9 (thinking on): its ledger.py already passed the hidden checks, but it was still debugging its own self-test, spending up to 30k thinking tokens on a single step, and hit the 100k ceiling just as it said it was done. Six cells ended like this (Qwen3.8-27B C9/C11/C12/C14, KAT C15, flash-next C8). Under DESIGN §8 a ceiling hit is a model failure. The same habit made Qwen3.8-27B coding take 16 h (median 45 min per level, against 1–13 min for the others).

## Engines and host (Adlerbot)

- **Speed has to be measured on its own.** Timing taken inside an agent job is skewed by tool calls and buffered streams. Measure decode tokens/s with three plain streamed completions of at least 512 tokens each, and take the median.
- **MLX gives no live token count.** Usage arrives only when generation ends, and `/metrics` returns 404. For liveness, use bytes on the response stream. Don't treat either as a speed measurement.
- **Some responses have no usage field.** Fall back to the live streamed count, label usage_source as streamed, and use the same fallback for the next request's remaining ceiling. Never treat missing usage as the model's fault.
- **A cold model switch can outlast `inferctl switch`'s own wait.** Large MLX loads after an Ollama model timed out with "model server unreachable". Keep checking `inferctl verify --model` for up to 15 minutes before calling it a test fault (`comparison/gates.py` controller).
- **inferctl reports the true loaded model**; `hermes status` can be stale. Ollama gives no process ID, so check identity by model and engine.

## Test and runner design

- **Tuning's candidate space must exclude combinations that the published guidance rules out** (thinking with greedy decoding). Tuning tasks are deliberately disjoint from scored tasks, so a bad pairing can pass tuning and fail only when scored.
- **A level's material holds only that level's rules: the spec and the example tests both.** C1's contract carried the shared rules for C3–C16, and test_public.py carried every level's examples. Laguna reasoned about features C1 doesn't have. Check that nothing a model sees at the bottom rung names a later feature. Judge the floor by every model's C1, not by one. The same holds for the checker: its API signature check required later levels' optional parameters and failed models that wrote exactly the C1 contract. Derive what is checked from the same per-level source as what is shown. Preserve the full reference signature as an explicit compatible form: C6–C10's full reserve has expires before expected, not a trailing extension; otherwise only defaulted trailing extras are accepted.
- **Run one model through one task of each family on the real setup before any full run.** Unit tests with fakes didn't catch the real engine behaviour above.
- **Project the schedule from the first measured cells, before the full run.** The ladder was sized by expected workload, not measured time. At level 7, Laguna, a fast model, took 17.5 min per cell, so the pilot needed over a week, against a two-day limit. Time a few levels on a fast and a slow model, scale by tokens/s, and resize before launching. After the one resize, the repeat pilot still measured 33.6 h per run, so three runs come to about 100 h. One slow model (Qwen3.8-27B coding, 16 h) dominates, so scaling by tokens/s underestimates models that use many tokens per level.
- **Stall detection: one fixed no-progress window** (300 s) across simple signals: stream bytes, worker log growth, worker and child CPU time, workspace writes. Calibrated per-phase windows built from millisecond baselines killed running tool calls; that cost four rounds of fixes.
- **A fault in one trial must never stop the run.** Record it, move on, retry it once at the end. The same goes for a failed holdout, which marks that model's tuning inconclusive. Halting everything breaks criterion 9 and turns every new fault into a paid fix turn.
- **The generation ceiling is fixed** at 100k tokens and enforced while streaming. A ceiling that depends on usage figures fails whenever usage is missing. A hit is a model failure when the request's wall time matches decoding at the model's measured tokens/s.
- **Shared logic lives in `comparison/runner.py`** (watchdog, monitor, stop logic) and is imported by tuning. Fix it there so every step gets the fix.
- **Each stage draws seeds from its own base** (tuning, smoke, pilot, scored). A shared seed formula made the pilot repeat smoke instances.
- **Don't mock `subprocess.run` on an imported shared module to suppress page rendering**: it also mocks real coding calibration and corrupts its evidence. Mock the renderer boundary, or render normally.
- **Tuning writes `step4-status.md`; only an explicit freeze writes `results/setups.json`.** A retune that didn't freeze left the pilot on the old setups. A guard caught it.
- **Build defensively, but not on every unknown.** Raising on every unexpected condition stopped the run again and again.

## Agents and tokens

- **Agents shouldn't stay in a turn while a run goes.** Each Hermes call resends about 40k tokens of context, so a turn costs 0.6–2.4M tokens. Start the runner detached, end the turn, and let a script wait for the runner.
- **Don't restart an agent mid-turn for small requests.** Collect them into the next turn. Restarts burned the Codex 5-hour window and once left two builders editing the same files.
- **Make a prompt rule a test.** A review prompt that said "change the lever after the third try" still allowed a fourth and fifth try. A hard limit in the supervisor stops the loop.
- **Unattended `claude -p` needs a long-lived token** (`claude setup-token`); the interactive login expires. Codex and Hermes print "quota exhausted (429)", not "HTTP 429". Match the real message, and test every supervisor path against fakes before relying on it.
- **Read Codex usage only from a fresh probe.** `codex exec` outside a git repo needs `--skip-git-repo-check`, or it fails silently, and a watcher then reads a stale rollout file and reports flat usage. Accept only a rollout written in the last 2 minutes. The daily cap's baseline is the day's first reading. A watcher started mid-day must be given that reading, not take the current one.
- **Only one supervisor at a time.** Several sessions can be open on this repo. Check `pgrep -fl supervise.sh` before starting one.
- **Never record a decision under someone else's name.** A builder once wrote a "sponsor correction" the sponsor never gave. A decision exists only in a file its owner wrote.
