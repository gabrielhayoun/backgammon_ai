# Spec: `backgammon_training`: TD(λ) self-play with a gradient test

**File:** `.knowledge/artifacts/tickets/BG-54/spec.md`
**Task ID:** BG-54
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Add the offline learner (Component 7, US-33, FR-305) in a new uv workspace member, `backend/training` (`backgammon_training`), that no other package imports and the server image never installs:
  - **the backward pass**, written by hand and proved by a finite-difference test (Q001, Q008);
  - **the flip and the targets**, in one small tested module, where TD-Gammon reproductions usually go wrong (Q002);
  - **TD(λ) with eligibility traces**, updating the weights after every move of a self-play game, with λ = 0.7 and a learning rate that falls from 0.1 to 0.01 (Q003);
  - **greedy self-play at 0 plies** on the engine, seeded, one game depending on its weights and its index only (Q004);
  - **rounds of games**, played on a frozen snapshot of the weights, by this process or by spawned workers, then replayed by the learner in order (Q005);
  - **a run folder**: float64 checkpoints that resume exactly, a learning curve against PubEval, and a command, `backgammon-train` (Q006, Q007).
- **Problem.** BG-55 must train a champion on the owner's machine for hours and gate it. It needs a learner it can trust before the campaign (a sign error in the flip wastes it), a command it can leave running and resume, a curve that says whether the network is learning, and a throughput figure that sizes the campaign (Risk 2, Risk 3).
- **Goals.** A learner that is correct before it is fast (PY600, PY601); one seed gives the same weights to the bit, in one process or many, and a resumed run equals an uninterrupted one; a speed that makes 100,000 games a matter of minutes; no new third-party package.

## Success Criteria

- **S001-PACKAGE**: `backend/training` is a workspace member, `backgammon-training`, that depends on `backgammon-ai`, the engine and numpy; import-linter forbids every other package to import it, and keeps it off the server's stack; the server image never installs it and its sources stay out of the Docker build context (AC 1).
- **S002-GRADIENT**: central differences on float64 copies agree with the analytic gradient of every parameter, for random weights and inputs, within `rtol` 1e-6 and `atol` 1e-8, as a parametrised test and a Hypothesis property, in both points of view (AC 2).
- **S003-FLIP**: after a move, the next position is valued for the other side; the target of the mover's earlier position is the flipped value (a win becomes a loss, a gammon won a gammon lost); terminal targets are the actual result as a five-vector for the winner and the loser; one small function does the flip (AC 3).
- **S004-TD-LAMBDA**: TD(λ) with eligibility traces updates the weights after each move, with λ = 0.7 and a rate falling from 0.1 to 0.01 over a planned number of games, all as settings; a hand-worked three-move game pins the update, and an independent reference learner, that keeps its trace from the mover's point of view and takes numeric gradients, ends on the same weights (AC 4).
- **S005-SELF-PLAY**: each side takes the play whose position its network values best, in one batch per decision, on the engine's fast generator, with seeded dice; one seed gives the same weights to the bit (AC 5).
- **S006-WORKERS**: a round of games may be played by spawned worker processes; how they share weights is fixed here (Q005); the single-process path is the reference, and the workers give the same weights (AC 6).
- **S007-COMMAND**: `backgammon-train` starts or resumes a run from a seed, a number of games and a folder; saves a checkpoint every N games; every K games plays a duplicate series against PubEval in the arena and appends the points per game to `curve.csv`; writes the run's provenance into the manifest; reports games per second (AC 7).
- **S008-TINY-RUN**: a tiny run is part of the suite and shows that the weights change and that the values of won games rise; the throughput, one process and many, is measured and recorded here (AC 8).
- **S009-GIT**: run folders are git-ignored (`runs/`); no weights are committed (AC 9).
- **S010-QUALITY**: `make check` and `make docs` pass; the new package is at 100% line and branch coverage; the AI chapter gets a page on training, and `AGENTS.md`, `architecture.md` and the package's README follow (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-TARGETS** (`targets.py`): `flip_outputs(outputs)` (`[1 - win, lose_gammon, lose_backgammon, win_gammon, win_backgammon]`), `flip_rows(rows)` (its linear part, on the first axis) and `result_vector(points)` (the winner's five-vector for 1, 2 or 3 points) (Q002).
- **F002-WEIGHTS** (`weights.py`): `Weights`, the four float64 arrays, writable, with `forward` (the network's arithmetic to the last bit), `network()`, `copy()`, `from_network`, `random(seed, hidden_units=, scale=)` (Q001).
- **F003-LEARNER** (`learner.py`): `Traces` and `TDLearner(weights, trace_decay=)` with `learn_game(trajectory, rate)`, `accumulate(...)` (the traces) and `update(delta, rate)` (Q001, Q003).
- **F004-SELF-PLAY** (`selfplay.py`): `Trajectory(inputs, points)`, `game_dice(seed, game)`, `play_game(network, roll, most_plies=)` (Q004).
- **F005-SETTINGS** (`settings.py`): `TrainingSettings(seed, hidden_units=80, initial_scale=0.1, trace_decay=0.7, rate_start=0.1, rate_end=0.01, planned_games=100_000, round_size=1)` with `learning_rate(game)`, `hyperparameters()` and `from_provenance()` (Q003, Q005).
- **F006-EVALUATION** (`evaluation.py`): `evaluate_against_pubeval(network, games=, seed=)` returns the arena's `Summary` (Q007).
- **F007-RUN** (`campaign.py`): `TrainingRun.create`, `.resume`, `.save`, `.train(options, log=, clock=, stop=)`; `RunOptions`, `RunReport`, `check_options`, `GameJob` and `play_job` (the workers' function) (Q005, Q006).
- **F008-COMMAND** (`cli.py`): `backgammon-train FOLDER --games N` and the flags of the settings and the cadences; exit status 0, 2 or 130 (Q006).
- **F009-ERRORS** (`errors.py`): `TrainingError`, `TrainingSettingsError` and `InvalidResultError` (both also `ValueError`), `UnfinishedGameError`, `RunFolderError`.

**Non-Functional Requirements**

- **N001-DETERMINISM**: one seed gives the same weights to the bit; a game depends on its snapshot and its index only; the number of workers never changes the weights (Q005).
- **N002-EXACT-RESUME**: a run of 40 games and a run of 20 resumed to 40 end on the same weights, to the bit (Q006).
- **N003-SPEED**: about 120 games a second in one process on this machine when it is quiet, 70 to 95 when it is busy (Q009).
- **N004-ENGINE-ONLY**: the engine is the only source of rules: the self-play's games are the arena's, game for game, with the same dice (Q004).
- **N005-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings (PY400, PY401); 100% coverage of the package; no test over a few seconds but the spawn test (Z305).

**Dependencies**

- **D001-BG-53**: the network, its encoding, outputs, model files and evaluator (`backgammon_ai.td`), whose public names the learner uses; `TDNetwork` is read-only, so the learner keeps its own arrays.
- **D002-BG-31-BG-33**: the arena's duplicate-dice series and PubEval, for the curve.
- **D003-ENGINE**: `legal_plays` (BG-8), `Board`, `Dice`; the search's `Position`, `child` and `points_won` (BG-47) for the positions after a play.
- **D004-ADR-013**: the learner's recipe; ADR-012: spawned workers.
- **D005-DOWNSTREAM**: BG-55 gates and promotes what this package trains.

**Edge Cases**

- **E001-OPENING-DOUBLE**: a double opening roll is drawn again.
- **E002-NO-LEGAL-MOVE**: the empty play is a move: the position changes sides, and the learner sees it.
- **E003-LAST-MOVE**: the last mover is the winner; the target of its last position is the actual result, and the loser learns by the traces and the flip.
- **E004-ENDLESS-GAME**: an untrained network may play a game that does not end (a 4-unit network did, at the first game of seed 2); after 10,000 moves the game is given up, not learned from, counted, and logged; the run goes on (Q004).
- **E005-ONE-MOVE-GAME**: a game of one move (never played in standard backgammon) learns from its result alone.
- **E006-ROUND-IN-THE-MIDDLE**: a number of games, or a cadence, that cuts a round is refused before anything is written.
- **E007-INTERRUPT**: the first Ctrl-C stops after the round in progress with a checkpoint; a second interrupts at once; workers ignore Ctrl-C.
- **E008-SCRATCH-CHECKPOINT**: a checkpoint is written in a scratch folder and moved into place, so a write that fails leaves the earlier one.

**Out of Scope**

- Gating, promotion and the champion (BG-55); 1-ply training or exploration; a faster learner or encoding (Q009 shows they are not needed yet); Rust (BG-9's option).

## Technical Approach

- **Correct before fast (PY600, PY601).** The backward pass, the flip and the targets are written and proved first: the gradient test, the hand-worked game and an independent reference learner. The measure came after: a game's time splits about evenly between playing it and learning from it (5.6 and 5.8 ms), with no hot spot worth the complexity (Q009).
- **Test first (Y415):** every module's tests were written before it; the reference learner and the numeric Jacobian live in the test helpers and use nothing of the learner's code.
- **The arena is the oracle of the rules:** a test plays whole games through the arena's loop, with the match decider and the search bot, on the same dice, and finds the same results.

### Related ADRs

- `ADR-013`: numpy TD training: the recipe (decision 6) and the gradient test as the proof (decision 7); no new ADR, the choices below refine it.
- `ADR-012`: workers are spawned.
- `ADR-002`: the engine stays pure; the server never depends on training.

### Code Quality Considerations

- PY611 (vectorised numpy), PY301 (frozen values: settings, options, report, trajectory), PZ115 (services are plain classes: `Weights`, `TDLearner`, `TrainingRun`), PY302 (pure functions: the flip, the targets, the dice), PY500 and PY507 (one hierarchy), PY109 (typed arrays, no `Any`), Y413 (doctests), Y414 (the gradient and the learner as properties), Z304 (edge cases above), Z400 (named constants).

## Detailed Component Design

- **C001-TARGETS**: `F(v) = A v + c` with `A v = [-v0, v3, v4, v1, v2]` and `c = [1, 0, 0, 0, 0]`. `A` is a signed permutation: its own inverse and transpose.
- **C002-BACKWARD** (in `TDLearner.accumulate`): for outputs `o = s(h W2 + b2)` and hidden `h = s(x W1 + b1)`, with `s' = s (1 - s)`, per output `k`: `do_k/db2_m = o_k (1 - o_k)` if `k = m`; `do_k/dW2[j, m] = h_j` times that; `do_k/db1_j = W2[j, k] o_k (1 - o_k) h_j (1 - h_j)`; `do_k/dW1[i, j] = x_i` times that.
- **C003-TRACES**: five traces, one for each output of the side that opened the game, each the shape of a parameter array. A move of the other side adds `A` times the gradient rows. The TD error of that move is flipped the same way. Because `A` is orthogonal, the update is the same whichever side is taken as the first.
- **C004-LEARN-GAME**: for each move `t` of a trajectory: values of `x_t` and `x_{t+1}` in one 2-row forward pass with the weights as they are; target = `F(V(x_{t+1}))`, or the result after the last move; `delta = target - V(x_t)`; traces decay by λ and add the gradient; `w += rate * sum_k delta_k z_k`.
- **C005-PLAY-GAME**: start position, opening roll; each move: `legal_plays`, `child` for each play, `points_won`, one `encode_batch`, one network pass, clamped equity; a finished child is worth its points, the others minus their equity for the opponent; `argmax`, the first of equal values; the chosen child's row is the next position's inputs. One play only: no pass of the network.
- **C006-ROUND** (`TrainingRun.train`): per round, `network = weights.network()` (the snapshot), the games `first .. first + round_size - 1` played from `game_dice(seed, index)` (here or by `ProcessPoolExecutor` on a spawn context, `pool.map` keeping the order), then `learn_game` for each, in order, at `learning_rate(index)`; a game given up is skipped. After the round: a checkpoint if `games_done % checkpoint_every == 0`, an evaluation if `% evaluate_every == 0`, a progress line every `log_every` games, the stop request.
- **C007-FOLDER**: `weights.npz` and `manifest.json` (the AI package's format, float64), written into a scratch folder inside the run's and moved into place; provenance: run id, games, seed, hyperparameters (`algorithm`, `hidden_units`, `initial_scale`, `trace_decay`, `rate_start`, `rate_end`, `planned_games`, `round_size`); `curve.csv` with `games,points_per_game,low,high,win_rate,evaluation_games`.
- **C008-COMMAND**: arguments, then `RunOptions` and the new run's settings are checked before the folder is written; a folder with a checkpoint resumes, with the run's settings and any flag given over them (seed, hidden units and initial scale must match); `_graceful_stop` is the first-Ctrl-C handler.

## Testing Strategy

- **U001-GRADIENT** (`test_gradient.py`): 15 parametrised cases (1, 2 and 5 hidden units), the full 196-80-5 network on a real position, saturated units, an input of zeros, and a Hypothesis property (1 to 4 units, scales up to 2.5, inputs in 0 to 3); each in both points of view. The largest disagreement measured is 1.0e-10 absolute and 7.6e-8 relative, against `atol` 1e-8 and `rtol` 1e-6.
- **U002-TARGETS** (`test_targets.py`): the flip by hand, against `Probabilities.flipped()`, involution and equity negation as properties, batches, no side effect on the argument, `flip_rows`, the flip as an affine map, the result vectors of 1, 2 and 3 points for the winner and the loser, bad points refused.
- **U003-LEARNER** (`test_learner.py`): the hand-worked three-move game (Q003), a one-move game, the second mover's own point of view, traces reset per game, a rate of zero, against the reference learner (1, 2, 3 and 6 moves, 1 to 3 points, λ 0, 0.7 and 1) and as a property, five positions that learn their results.
- **U004-SELF-PLAY** (`test_selfplay.py`): finished, won, valid inputs (15 checkers a side), the first row is the start, reproducible to the bit, games differ by seed and index, eight games equal the arena's with the same dice, a double opening is rolled again, an endless game is refused, the dice.
- **U005-SETTINGS-WEIGHTS** (`test_settings.py`, `test_weights.py`): ranges, the schedule (a property: never rises, within its ends), the manifest round trip and its refusals; the forward pass equal to the network's to the last bit, copies, snapshots, pickling.
- **U006-RUN** (`test_campaign.py`): the first checkpoint, a short run, the same seed twice and another seed, resume equals uninterrupted (rounds of 1 and 2), stop and resume, a finished run, the tiny run (Q010), two workers equal one process, a worker's game, a game given up, `ignore_interrupt`, the curve and its append, a failed write leaves the checkpoint, tuning on resume, the refusals of a resume (no checkpoint, float32, another algorithm, a corrupt file), options out of range or cutting a round, the speed on a scripted clock.
- **U007-COMMAND** (`test_cli.py`, `test_evaluation.py`): a new run, a resume, a tuned resume, the curve, workers, usage errors that leave nothing behind, a corrupt checkpoint, `--help`, the stop (exit 130), the Ctrl-C handler through a real signal; the evaluation's pairs, determinism and sign.
- **U008-PACKAGE** (`test_package.py`): version, `py.typed`, the three runtime dependencies, exports, the errors, the script, and that the server's dependency closure in `uv.lock` and the Docker context leave the package out.
- **M001-MANUAL**: a 2,000-game run with its curve (the log is in the training page).

## Risk Assessment

- **R001-SIGN-ERRORS** (Risk 3): the flip is one function, tested alone, against `Probabilities.flipped()`, in the gradient test and in the reference learner, whose trace is kept in the other point of view.
- **R002-NO-CONVERGENCE** (Risk 3): the learner is proved; whether the recipe reaches PubEval is BG-55's campaign. A 2,000-game run moves the network from -2.34 to -1.73 points a game against PubEval, and a 5,000-game run beats Random by 2.5 points a game from 2,000 games on (the training page).
- **R003-SPEED** (Risk 2): measured, Q009: 100,000 games take about a quarter of an hour.
- **R004-ENDLESS-GAMES**: early games of a small or unlucky network may not end; they are given up and counted. A run whose games are all given up learns nothing, and its log says so.
- **R005-OVERSUBSCRIBED-BLAS**: with several workers, a multithreaded BLAS could oversubscribe the machine; none showed on macOS (Accelerate). On Linux, limit BLAS to one thread in the workers if a benchmark shows it (BG-55).

## Open Questions

Every question is decided; the decisions are recorded for BG-55.

### Q001-PACKAGE-LAYOUT

`backend/training/src/backgammon_training/` with `weights`, `targets`, `learner`, `selfplay`, `settings`, `evaluation`, `campaign`, `cli`, `errors`; `backgammon-ai`, `backgammon-engine` and `numpy==2.5.5` (the AI package's, released on 2026-11-15) as dependencies; the script `backgammon-train`. The learner keeps its own writable float64 arrays (`Weights`) because `TDNetwork` is read-only, and builds a `TDNetwork` to play, evaluate and save. Its forward pass repeats the network's two lines, and a test checks the two agree to the last bit. The learner imports the AI package's `td`, `search` and `arena`. The import contracts: numpy's allowed importers gain `backgammon_training`; only `backgammon_training` may import the arena; nothing imports `backgammon_training`; it imports no protocol, server, web or database module.

### Q002-PERSPECTIVE-AND-TARGETS

Every value is for the side on roll. The target of the mover's position is `flip_outputs` of the raw outputs of the next position, not of the clamped ones: the clamp is a reading rule for the bots, and the learner differentiates the raw outputs. The traces keep one point of view, the side that opened the game (position 0): a move of the other side adds `flip_rows` of its gradient and flips its TD error. The alternative, rotating the traces at every move, copies 78,000 numbers a move; the test helpers implement it as the independent reference. Terminal: the last mover is the winner, and its target is `result_vector(points)`.

### Q003-UPDATE-RULE

The semi-gradient TD(λ) of Sutton and Barto (section 12.2), without discount, online (a change after every move), for five outputs, with a trace for each: `z_t = λ z_{t-1} + dV(x_t)/dw`, `delta_t = target_t - V(x_t)`, `w += rate * sum_k delta_t[k] z_t[k]`. `V(x_t)` and `V(x_{t+1})` are computed with the weights as the moves before left them. Traces restart at every game. The rate falls in a straight line, from 0.1 at game 0 to 0.01 at `planned_games` (100,000 unless the run says otherwise; the command takes `--games` for a new run), and stays there; both ends exact. The worked example: three moves, zero weights, λ = 0.7, rate 0.1, a gammon for the side that moves last. Every output is 0.5 and every slope 0.25; the first two moves have no error (the flip of 0.5 is 0.5); the bias trace is `0.3725 I + 0.175 A`; the output biases change by `[0.009875, 0.009875, -0.027375, -0.009875, -0.027375]` and every output weight by half as much; the hidden weights, whose gradient needs a nonzero output weight, do not change.

### Q004-SELF-PLAY

A greedy network plays both sides, at 0 plies, as the TD bots will: the values are the evaluator's (the clamped outputs' equity), a finished game is worth its points, ties go to the lowest play id, so a game is the 0-ply search bot's game; a test plays eight games both ways, on the same dice, through the arena's match decider, and finds the same results. Plays come from `legal_plays` on a `Board` built from the position; the positions after them from the search's `child` and `points_won`. A forced move (one play) skips the network. A game that does not end in 10,000 moves is given up: not learned from, counted, logged (`given up`), and the run goes on, since a crash hours into a campaign would be worse; early games are long (the median is 77 moves for 80 hidden units, the longest of 80 first games 1,133; a 4-unit network gave up 3 in 80 at 4,000 moves). No exploration: the dice explore.

### Q005-ROUNDS-AND-WORKERS

The ticket proposes frozen snapshots with the learner replaying finished games. Done as one rule for every path: a round of `round_size` games is played on the weights as they stand at its start, then replayed in order, learning after each move. With a round of 1, each game is played on the weights the last one left, and a worker count of 1 is the reference. The games of a round depend on the snapshot and their index only, so the weights depend on the seed, the games and the round size, never on the workers; the same weights come from one process and from two workers (a test). Games are played from `game_dice(seed, index)`, one seeded source each, so a game never depends on the games around it. The workers are spawned (ADR-012), ignore Ctrl-C, and get the frozen network with each job. Options that cut a round (games, checkpoint or evaluation cadence not a multiple of the round size) or more workers than games in a round are refused. Measured (Q009): the learner's replay is serial and costs as much as the games, so the workers raise the speed little; the default is one process.

### Q006-RUN-FOLDER-AND-RESUME

A folder holds `weights.npz`, `manifest.json` (float64, the AI package's format) and `curve.csv`. The manifest's provenance holds everything the run learns with, so a folder alone resumes. Resuming is exact: the weights are float64, the dice come from the seed and the game's index, and the traces restart with every game; a test compares the manifests' SHA-256 of a run of 8 games with a run of 4 resumed to 8, for rounds of 1 and 2. A resumed run keeps its seed, hidden units and initial scale (a flag that differs is an error) and may change the others (tuning; the manifest records the last). The first call of a new run writes a checkpoint at 0 games, so a folder is a run from the start. Checkpoints go through a scratch folder inside the run's and are moved into place. The first Ctrl-C stops the run after its round with a checkpoint (exit 130). The settings and options of a new run are checked before the folder is written.

### Q007-CURVE

Every `--evaluate-every` games (1,000 by default; 0 for never), and at the start of a new run, the network plays `--evaluation-games` (200) games against PubEval at 0 plies, in duplicate pairs, from the run's seed, so every point of a curve and every run is measured on the same dice. 200 games take about 5 seconds (25.7 ms a game); the interval is the arena's, over the pairs. The row goes to `curve.csv` and to the log. Evaluation time is left out of the speed.

### Q008-GRADIENT-TOLERANCE

Central differences, step 1e-6, `rtol` 1e-6, `atol` 1e-8. The truncation error of central differences is of the order of the step squared times the third derivative, about 1e-12 here; the rounding error, of the order of 1e-16 over the step, about 1e-10, and that is the largest disagreement measured (1.0e-10 absolute, 7.6e-8 relative on entries above 1e-3). Both points of view are tested: the flipped gradient is `flip_rows` of the numeric one.

### Q009-THROUGHPUT

Recorded on 2026-12-25 on an Apple M4 Max (14 cores), CPython 3.13, numpy 2.5.5 on Accelerate, 80 hidden units, `backgammon-train ... --evaluate-every 0`, other work on the machine (load average 4 to 7):

| Run | Games a second | Moves a game |
|---|---|---|
| 1 process, 1,500 games, seed 11 | 122.9 | 46.7 |
| 1 process, 2,000 games, with the curve (`bg54-train.txt`) | 93.3 | 44.0 |
| 4 workers, rounds of 16, 3,200 games | 106.5 | 53.5 |
| 8 workers, rounds of 32, 3,200 games | 116.6 | 53.7 |

At 70 to 95 games a second under heavier load, and 123 on a quiet machine. Per game, the self-play costs about 5.6 ms and the learner's replay about 5.8 ms (the same games, one process, measured apart); with 8 workers the games cost 0.9 ms a game of the round and the replay 6.6 ms, so the learner is the limit: about 130 games a second. The profile of 60 games, which inflates Python calls and so favours the learner: the learner 38% (the trace update of the hidden weights, a 5 by 196 by 80 array, most of it), self-play 61% (the fast move generator 25%, encoding and the network 15%, the rest in building plays and positions). For BG-55: plan on 80 to 100 games a second in one process, since games grow longer as the network learns (61 moves a game after a few thousand in one run): 100,000 games take 17 to 21 minutes and 300,000 about 50 to 63, plus 5 seconds of evaluation for each `--evaluate-every` games (60 evaluations for 300,000 games with 5,000 between, 5 minutes). Workers do not pay yet. If they ever must, the next steps, in order: a learner that keeps the trace as a history of factors and multiplies it out (an estimate, not built: it should halve the replay), then workers.

### Q010-SMOKE-TEST

The ticket asks for a test that a few hundred games measurably improve the network against a random-playing baseline, "if that is reliable". It is not: against Random an untrained network is already ahead (the seeded 80-unit network won 58% of 200 games) and training first makes it worse (41% at 500 games, 48% at 1,000) before it learns (73% at 1,500, 100% and +2.65 points a game from 2,000 games, and 2.5 to 2.7 to 5,000: seed 2, rates from 0.1 to 0.01 over 5,000 games). A test over 2,000 games would take half a minute. Instead, the tiny-run test measures what training provably moves in 100 games (about 2 seconds): the network's win chance at the position just before a game is won (the winner on roll) minus the one at the position before it (the loser on roll), over 30 fresh games, rises by at least 0.02 (it rose by 0.035 to 0.060 in the seeds tried, 1 to 3, from about 0). Together with the reference learner and the 2,000-game run, that is the evidence that it learns.

### Q011-SHARED-FILES

`pyproject.toml` (workspace config: ruff, coverage, pytest paths, import contracts), `Makefile` (`PY_PACKAGES`), `docs/conf.py` (autoapi), `.dockerignore` (the package's sources stay out of the build context; `uv sync --frozen --package backgammon-server` was checked to install the same packages without the folder), `uv.lock` (the new member), `AGENTS.md` (the tree and the quick reference), `architecture.md`, the AI chapter. `.github/` is untouched: the nightly's property run (`e2e.yml`, one job per package) does not list `backend/training` yet, and the owner decides whether it should.
