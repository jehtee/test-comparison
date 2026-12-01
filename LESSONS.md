# Lessons from this test

What failed while building and running this test, why, and what works. Read this before fixing a failure: if it's listed, apply the known fix. Add a line when a new kind of failure is fixed. Replace a line when its fix changes; don't keep superseded advice. The evidence is in `results/sponsor-ruling-*.md`.

## Engines and models (Adlerbot)

- **Speed has to be measured on its own.** Timing taken inside an agent job is skewed by tool calls and buffered streams. Measure decode tokens/s with three plain streamed completions of at least 512 tokens each, and take the median.
- **MLX gives no live token count.** Usage arrives only when generation ends, and `/metrics` returns 404. For liveness, use bytes on the response stream. Don't treat either as a speed measurement.
- **Some responses have no usage field.** Fall back to the live streamed count, label usage_source as streamed, and use the same fallback for the next request's remaining ceiling. Never treat missing usage as the model's fault.
- **Model type support varies by engine.** MLX can't load qwen4_exp (Qwen3.8-Flash-Next); Ollama can. Check the load log before blaming the model.
- **gpt-oss Harmony tool syntax isn't parsed** by the host engine; it arrives as plain text. The owner removed gpt-oss from the test.
- **A cold model switch can outlast `inferctl switch`'s own wait.** Large MLX loads after an Ollama model timed out with "model server unreachable". Keep checking `inferctl verify --model` for up to 15 minutes before calling it a test fault (`comparison/gates.py` controller).
- **Tool-call format failures belong to the model** when the same parser accepted an earlier call from it in the same job (Devstral). Evidence the engine never exposes, such as raw pre-parser tokens, can't decide a ruling, so don't wait for it.
- **inferctl reports the true loaded model**; `hermes status` can be stale. Ollama gives no process ID, so check identity by model and engine.

## Runner design

- Don't mock `subprocess.run` on an imported shared module to suppress page rendering: it also mocks real coding calibration and corrupts its evidence. Mock the renderer boundary, or render normally.

- **Stall detection: one fixed no-progress window** (300 s) across simple signals: stream bytes, worker log growth, worker and child CPU time, workspace writes. Calibrated per-phase windows built from millisecond baselines killed running tool calls; that cost four rounds of fixes.
- **A fault in one trial must never stop the run.** Record it, move on, retry it once at the end. The same goes for a failed holdout, which marks that model's tuning inconclusive. Halting everything breaks criterion 9 and turns every new fault into a paid fix turn.
- **The generation ceiling is fixed** at 100k tokens and enforced while streaming. A ceiling that depends on usage figures fails whenever usage is missing. A hit is a model failure when the request's wall time matches decoding at the model's measured tokens/s. Hidden reasoning (Ollama inkling) reports in usage but barely streams, so the streamed count isn't evidence against the hit.
- **Shared logic lives in `comparison/runner.py`** (watchdog, monitor, stop logic) and is imported by tuning. Fix it there so every step gets the fix.
- **Each stage draws seeds from its own base** (tuning, smoke, pilot, scored). A shared seed formula made the pilot repeat smoke instances.
- **Greedy decoding (temperature 0) can collapse into repetition on open-ended reasoning.** On clean level-1 material, Laguna wrote "Alright, I'm writing the code now" 249 times and never wrote code. That's a model failure at its tuned setup, not a test fault. Check the material is clean before ruling it either way.
- **Scope every file a model sees to its level, not just the spec.** Scoping CONTRACT.md wasn't enough: test_public.py still showed every later level's operations, and Laguna reasoned in loops about features it didn't need until the repetition guard cut it off.
- **Run one model through one task of each family on the real setup before any full run.** Unit tests with fakes didn't catch the real engine behaviour above.
- **Project the schedule from the first measured cells, before the full run.** The ladder was sized by expected workload, not measured time. At level 7, Laguna, a fast model, took 17.5 min per cell, so the pilot needed over a week, against a two-day limit. Time a few levels on a fast and a slow model, scale by tokens/s, and resize before launching.
- **A level's task text holds only that level's rules.** C1's contract carried the shared rules for C3–C16, and a model looped on them and failed C1 with nothing written. A ladder with no floor ranks nothing. Check that the bottom rung's text names no later feature. Scoping didn't stop Laguna's C1 loop (temperature 0, thinking on); it looped on unstated error order instead. So a single model's loop at C1 is a model result: judge the floor by every model's C1, not by one.
- **Build defensively, but not on every unknown.** Raising on every unexpected condition stopped the run again and again.

## Agents and tokens

- **Agents shouldn't stay in a turn while a run goes.** Each Hermes call resends about 40k tokens of context, so a turn costs 0.6–2.4M tokens. Start the runner detached, end the turn, and let a script wait for the runner.
- **Don't restart an agent mid-turn for small requests.** Collect them into the next turn. Restarts burned the Codex 5-hour window and once left two builders editing the same files.
- **Make a prompt rule a test.** A review prompt that said "change the lever after the third try" still allowed a fourth and fifth try. A hard limit in the supervisor stops the loop.
- **Unattended `claude -p` needs a long-lived token** (`claude setup-token`); the interactive login expires. Codex and Hermes print "quota exhausted (429)", not "HTTP 429". Match the real message, and test every supervisor path against fakes before relying on it.
- **Read Codex usage only from a fresh probe.** `codex exec` outside a git repo needs `--skip-git-repo-check`, or it fails silently, and a watcher then reads a stale rollout file and reports flat usage. Accept only a rollout written in the last 2 minutes. The daily cap's baseline is the day's first reading. A watcher started mid-day must be given that reading, not take the current one.
- **Only one supervisor at a time.** Several sessions can be open on this repo. Check `pgrep -fl supervise.sh` before starting one.
- **Never record a decision under someone else's name.** A builder once wrote a "sponsor correction" the sponsor never gave. A decision exists only in a file its owner wrote.
