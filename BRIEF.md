# Brief: compare local models

From the sponsor to Hermes. The owner approved this brief by pushing it.

## Goal

Find out how the local models compare when they do agentic work through Hermes. The result is a ranking of the models, for each kind of work, that holds up beyond run-to-run noise.

The tasks are only a means to that ranking. They can be artificial. A good task is one that separates the models, not one that looks like real work.

## Who does what

- **Owner:** sets the goal, approves this brief, and reads the results.
- **Hermes:** designs, builds and runs the test. The local models are its subjects. Hermes builds the test with a model the owner chooses, and that model can't be one of the subjects.
- **Sponsor (Claude):** wrote this brief. It reviews Hermes's design against the acceptance criteria below before any scored run. It reads every failure, decides whether the model or the test caused it, and reviews the results. It doesn't build the test, run it, or do the tasks.
- **Frontier controls (Sonnet, Terra):** they do the same scored tasks, and their results are shown next to the local models' as a reference. They aren't ranked with the local models and don't gate anything.

## Subjects

| Model | Engine |
|---|---|
| TensorFold/Laguna-S-2.1-MLX-4bit | MLX |
| mlx-community/Devstral-Small-2-24B-Instruct-2512-4bit | MLX |
| mlx-community/KAT-Coder-V2.5-Dev-OptiQ-4bit | MLX |
| mlx-community/Mistral-Small-4-119B-2603-4bit | MLX |
| mlx-community/Qwen3.8-27B-4bit | MLX |
| mlx-community/gemma-4-31b-it-4bit | MLX |
| inkling-2-mini | Ollama |
| qwen3.8-flash-next:125b-mlx | Ollama |
| qwen4:35b-a3b-nvfp4 | Ollama |

A model below 15 tokens/s on the inference host is out.

## Acceptance criteria

The sponsor checks the design against each of these before any scored run.

1. **It separates the models.** Each task comes in several sizes or difficulty levels. A model's score is how far up it gets, not a pass or fail on a single big job. A task that every subject passes, or every subject fails, says nothing and is replaced.
2. **Tasks are independent.** Each one starts from a fixed, known state. A failure costs only that task, never the tasks after it.
3. **A script does the grading.** Every task has a known correct result and a check script, so the score involves no judgement calls.
4. **The checks are tested before the models are.** Each check must pass a reference solution and fail a deliberately broken one, both built at the state the task starts from. Before any scored run, every subject goes through the real path once: it loads, does one trivial Hermes job, and has its result checked. Any fault there is fixed before scoring starts.
5. **Each model runs at its own best setup.** This covers context size, thinking mode, subagents, sampling and anything else Hermes or the engine lets you set. The setup is chosen on tuning tasks that are not scored tasks, and is recorded per model.
6. **Every run is classified, with its evidence kept.** A run ends as a pass, a model failure, or a test fault. Test faults are fixed and the run is redone. A test fault never counts against a model.
7. **Three runs per task per model.** A gap between two models counts only if it's larger than each model's own spread across its runs.
8. **There's more than one kind of work.** At least planning from a spec and writing code. The results show whether the kinds of work rank the models in the same order. If they don't, report that rather than forcing a single ranking.
9. **Nothing stops or waits silently.** A stalled run is detected by lack of progress, not by a fixed clock. When a model repeats itself without progress, the runner rules out a test fault, tells the model what it is repeating, and lets it go on; after three failed recoveries the run is a model failure. One model's failure never halts the round. The owner is told when a round ends or stops, without having to ask.
10. **A full round fits in about two days.**
11. **One change per round.** Before a round runs, it states what it must show.

## Ranking

No time limit decides a score: a fixed clock would favour fast models over good ones. A level ends as a pass as soon as its check passes. The only cap is a runaway backstop against endless loops, counted in tokens and the same for every model. Models are ranked first on their scores from the checks. Speed only breaks ties. Results show each model's actual time and its median time per level.

## Deliverables

- The test itself in this repo: tasks, reference solutions, checks and the runner.
- A results page per round: every model and each kind of work, with spread, tokens/s and the setup used. The controls are shown alongside.
- A short findings note: the ranking for each kind of work, and anywhere it doesn't hold.

## Constraints

- All test material is synthetic. No real clients, people or organizations.
- This is a new test. Don't reuse earlier test harnesses, rounds or results.
- The inference host only serves models. Nothing is installed or stored there for the test.
- Results go in git. Workspaces and other run artifacts don't.

## Order of work

1. Hermes writes the design in `DESIGN.md`: the tasks and their sizes, the checks, the tuning step and the runner.
2. The sponsor reviews it against the acceptance criteria, and Hermes revises it.
3. Hermes builds the test, and tests the checks and the real path (criterion 4).
4. Each model is tuned (criterion 5).
5. The scored round runs.
6. The sponsor reviews the failures and results, and writes the findings note.
