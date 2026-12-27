# TD Training

The learner of the M4 rung of the [bot ladder](03-bot-ladder.md): the `backgammon_training` package teaches the [TD network](09-td-network.md) by playing it against itself, offline, and writes what it learns as model files that `backgammon_ai.td` reads. BG-54 built it; BG-55 used it to train the first champion, which the [champion](12-td-champion.md) page gates and records. It is a tool of its own: nothing imports it, and the server's image never installs it (an import contract and the Docker build enforce both). This page describes how to run it, the update rule and where the sign errors hide, the self-play, how a run is made exact and resumable, the learning curve, its speed, and how it is tested. The decisions are recorded in ADR-013, `.knowledge/artifacts/architecture/ADR-013-numpy-td-training.md`, and the design in the BG-54 spec, `.knowledge/artifacts/tickets/BG-54/spec.md`.

## Running it

```bash
# a new run: 100,000 games, a checkpoint every 5,000, a curve point every 5,000
uv run backgammon-train runs/first --games 100000 --seed 1 \
    --checkpoint-every 5000 --evaluate-every 5000

# stop it with Ctrl-C (it saves a checkpoint after the round in progress), then continue:
uv run backgammon-train runs/first --games 300000

# tune the rates on the way (the seed and the network's size stay the run's)
uv run backgammon-train runs/first --games 300000 --rate-end 0.005 --planned-games 300000
```

`runs/` is git-ignored. The folder holds the run:

| File | What it is |
|---|---|
| `weights.npz`, `manifest.json` | The checkpoint: a model in the [network's format](09-td-network.md), in float64, so that a resumed run continues exactly. The manifest's provenance records the run's id, the games played, the seed and every setting. |
| `curve.csv` | One row for each evaluation against PubEval: `games,points_per_game,low,high,win_rate,evaluation_games`. |

If the folder holds a checkpoint, the command resumes it and plays until the run has `--games` games in all; otherwise it starts a new run. What a flag does not give is the default of a new run, or the run's own value when resuming; the trace decay, the rates, the planned games and the round size may be changed on resume, the seed, the hidden units and the initial scale may not.

| Flag | Default | Meaning |
|---|---|---|
| `--games N` | required | The games the run has played when it stops, in all. |
| `--seed S` | 0 | Draws the first weights and the dice of every game. |
| `--hidden-units H` | 80 | The hidden layer's size. |
| `--initial-scale` | 0.1 | The first weights are drawn in this range, both ways. |
| `--trace-decay` | 0.7 | Lambda. |
| `--rate-start`, `--rate-end` | 0.1, 0.01 | The learning rate falls in a straight line from the first to the second. |
| `--planned-games` | `--games` | The games over which it falls; it stays at its end after them. |
| `--round-size R` | 1 | The games played on one snapshot of the weights (see below). |
| `--workers W` | 1 | Processes that play the games of a round; needs `--round-size` of at least `W`. |
| `--checkpoint-every` | 1,000 | Games between checkpoints (a multiple of the round size). |
| `--evaluate-every` | 1,000 | Games between evaluations against PubEval, and one at the start of a new run; 0 for never. |
| `--evaluation-games` | 200 | Games of an evaluation, in duplicate pairs: even, 4 or more. |
| `--log-every` | 500 | Games between progress lines. |
| `--run-id` | the folder's name | The run's name in the manifest. |

It logs to standard output and the errors to standard error. The exit status is 0 when the run ends, 2 for a usage error or a folder that cannot be used (nothing is written for a command that cannot go), and 130 after Ctrl-C. The log of a run of 2,000 games is further down.

## The update rule

The learner replays a finished game one move at a time and changes the weights after each. It is the textbook semi-gradient TD(lambda) (Sutton and Barto, section 12.2), without discount, for a network of five outputs. At move `t`, with `V(x)` the network's raw outputs for the position `x` of the side on roll and `w` the weights now:

```text
delta_t = target_t - V(x_t)                       the TD error, five numbers
z_t     = lambda * z_{t-1} + dV(x_t)/dw           one trace for each output
w       = w + rate * sum_k delta_t[k] * z_t[k]
```

`target_t` is what the mover's position should have said: the flip of the network's outputs for the next position, which the opponent has on roll, or, after the game's last move, the actual result. The traces restart at every game. `V(x_t)` and `V(x_{t+1})` are computed with the weights as the moves before left them. The rate falls from 0.1 to 0.01 over the planned games, `rate_start (1 - p) + rate_end p` with `p` the share of the planned games played.

### The flip

Where TD-Gammon reproductions go wrong is the perspective: every output is for the side on roll, so after a move the next position's outputs are the opponent's. The flip is one small function, `flip_outputs` in `backgammon_training.targets`:

```text
flip([win, win_gammon, win_backgammon, lose_gammon, lose_backgammon])
    = [1 - win, lose_gammon, lose_backgammon, win_gammon, win_backgammon]
```

A finished game gives the target outright, a five-vector of the result: `[1, 0, 0, 0, 0]` for a single game won, `[1, 1, 0, 0, 0]` for a gammon, `[1, 1, 1, 0, 0]` for a backgammon; the loser's is its flip, `[0, 0, 0, 0, 0]`, `[0, 0, 0, 1, 0]`, `[0, 0, 0, 1, 1]`. The last move of a game is always the winner's. The targets use the raw outputs, not the clamped ones: the clamp is how the bots read the network, and the learner differentiates the raw outputs, whose derivative is `s (1 - s)`.

The traces keep one point of view, that of the side which opened the game. The flip is affine, `F(v) = A v + c`, and its linear part `A` (the win negated, the gammons swapped) flips the rows of a gradient: the gradient of `1 - win` is minus the gradient of the win. A move of the other side adds `A` times its gradient to the traces, and its TD error is flipped by `A` too. `A` is its own inverse and transpose, so the update is the same whichever side is taken as the first. The alternative, rotating the whole trace at every move, copies 78,000 numbers a move; the tests use it as the independent reference.

### The backward pass

It is written by hand. For the outputs `o = s(h W2 + b2)`, the hidden units `h = s(x W1 + b1)` and `s' = s (1 - s)`:

- `do_k/db2_m = o_k (1 - o_k)` if `k = m`, else 0, and `do_k/dW2[j, m] = h_j` times that;
- `do_k/db1_j = W2[j, k] o_k (1 - o_k) h_j (1 - h_j)`, and `do_k/dW1[i, j] = x_i` times that.

### The proof

Nothing is optimised before it is proved (PY600): three tests of different kinds.

- **The finite-difference test.** Central differences (step 1e-6) on float64 copies of the weights agree with the analytic gradient of every parameter, for random weights and inputs, within `rtol` 1e-6 and `atol` 1e-8: parametrised (1, 2 and 5 hidden units, five seeds each), on the full 196-80-5 network at a real position, with saturated units, and as a Hypothesis property; each in both points of view, the flipped gradient being the flip of the numeric one. The largest disagreement measured is 1.0e-10 absolute, 7.6e-8 relative on entries above 1e-3.
- **A worked game.** Three moves, lambda 0.7, rate 0.1, zero weights, a gammon for the side that moves last. Every output is 0.5 and every slope 0.25, so the first two moves have no error (the flip of 0.5 is 0.5), the trace of the biases, in the opener's point of view, is `0.3725 I + 0.175 A`, and the output biases change by `[0.009875, 0.009875, -0.027375, -0.009875, -0.027375]`, each output weight by half as much, and the hidden weights not at all, since their gradient needs an output weight that is not zero yet. The test checks exactly that.
- **An independent learner.** The tests' helper replays a game with plain loops and numeric gradients, keeps the trace from the point of view of the side that has just moved and rotates it at every move: a different formulation. The learner ends on the same weights, for games of 1, 2, 3 and 6 moves, every result, lambda 0, 0.7 and 1, and as a property.

## Self-play

A greedy network plays both sides, at 0 plies, as the TD bots will. A game starts from the standard position; a double opening roll is rolled again. For each move the engine's fast generator gives the legal plays, the search's `child` the positions they lead to, and one batch through the network values them all: a play that bears off the last checker is worth its points, any other minus its equity (the clamped outputs', as for the bots) for the opponent now on roll. The best wins, the lowest play id among equals, so a game is the 0-ply search bot's game: a test plays eight games through the arena's loop, with the match decider, on the same dice, and finds the same results. A forced move (one play) skips the network. The dice of a game come from `random.Random(f"{seed}/train/{game}")`, so a game depends on its weights and its index only.

An untrained network may play a game that does not end: the first game of a 4-hidden-unit network of seed 2 never did. A game that lasts 10,000 moves is given up: not learned from, counted, and shown in the log as `given up`. For 80 hidden units, all 80 first games of eight seeds ended, the median in 77 moves and the longest in 1,133.

## Rounds, workers and exact resume

A **round** is the unit of the loop. The weights are frozen as they stand, the `--round-size` games of the round are played on that snapshot, each from its own dice, here or in spawned worker processes (ADR-012); then the learner replays them in order, learning after each move. With a round of 1 each game is played on the weights the last one left, and one process is the reference. A game depends on its snapshot and its index only, so the weights a run ends on depend on the seed, the games and the round size, never on the workers: a test gets the same weights from one process and from two. The first Ctrl-C stops the run after its round, with a checkpoint; a second one interrupts at once; workers ignore Ctrl-C.

**Resuming is exact.** A checkpoint holds every weight in float64 and the games played; the dice come from the seed and the game's index; the traces restart with every game. A run of 8 games and a run of 4 resumed to 8 have the same SHA-256 of `weights.npz`, for rounds of 1 and 2. A checkpoint is written in a scratch folder inside the run's and moved into place, so a write that fails leaves the earlier one.

## The learning curve

Every `--evaluate-every` games, and at the start of a new run, the network plays `--evaluation-games` games against PubEval in the arena, at 0 plies, in duplicate pairs from the run's seed: every point of a curve, and of every run, is measured on the same dice. The row, with the arena's 95% interval over the pairs, goes to `curve.csv` and the log. 200 games take about 5 seconds (25.7 ms a game), which the speed leaves out.

## A run of 2,000 games

`backgammon-train runs/bg54-run --games 2000 --seed 54 --evaluate-every 1000 --evaluation-games 200 --checkpoint-every 500 --log-every 500`, recorded on 2026-12-25 on an Apple M4 Max with other work on the machine (load average 5 to 7):

```text
starting run 'bg54-run'
seed 54, 80 hidden units, lambda 0.7, rate 0.1 to 0.01 over 2,000 games, rounds of 1
curve: after 0 games, -2.335 points/game [-2.414, -2.256] against PubEval, win rate 0.0% (200 games)
games 500/2,000  44.1 moves/game  rate 0.0775  90.4 games/s  0:00:10 elapsed, 0:00:30 to go
curve: after 1,000 games, -1.850 points/game [-1.965, -1.735] against PubEval, win rate 2.5% (200 games)
games 1,000/2,000  45.0 moves/game  rate 0.0550  108.0 games/s  0:00:16 elapsed, 0:00:16 to go
games 1,500/2,000  44.0 moves/game  rate 0.0325  94.7 games/s  0:00:22 elapsed, 0:00:07 to go
curve: after 2,000 games, -1.730 points/game [-1.873, -1.587] against PubEval, win rate 4.5% (200 games)
games 2,000/2,000  42.8 moves/game  rate 0.0100  93.3 games/s  0:00:30 elapsed, 0:00:00 to go
done: 2,000 games in the run; this call played 2,000 in 0:00:30, 0:00:08 of it evaluating: 93.3 games/s training, 44.0 moves/game, 0 given up
```

The network climbs from -2.34 points a game against PubEval to -1.73: it is learning, and far from PubEval, which is expected: TD-Gammon needed tens of thousands of games. Against the Random bot the picture is clearer. A 5,000-game run (seed 2, rates from 0.1 to 0.01 over 5,000 games), measured on 200 duplicate games every 500: 58% of wins before training (an untrained network is already ahead of Random), then 41% at 500 games and 48% at 1,000 (it gets worse first), then 73% at 1,500 games, and 100% of wins and +2.65 points a game from 2,000 games on, still +2.54 at 5,000. That is why the suite has no test that a few hundred games beat Random: they do not reliably.

## Other shapes (BG-87)

`backgammon-train` also takes `--encoding tesauro-196-v1|expert-v1` and `--hidden-layers 160` or `128,64` (`--hidden-units` stays as an alias), for the variants of the [TD variants](19-td-variants.md) page; the learner's backward pass covers a second hidden layer, proved by the same finite-difference test, the worked game and the independent learner. A run's encoding and layers are fixed once it starts, and a run folder started before BG-87 resumes as before.

## Speed

Recorded on 2026-12-25 on an Apple M4 Max (14 cores), numpy 2.5.5 on Accelerate, 80 hidden units, evaluation off, other work on the machine:

| Run | Games a second | Moves a game |
|---|---|---|
| 1 process, 1,500 games | 122.9 | 46.7 |
| 1 process, 2,000 games (the run above) | 93.3 | 44.0 |
| 4 workers, rounds of 16, 3,200 games | 106.5 | 53.5 |
| 8 workers, rounds of 32, 3,200 games | 116.6 | 53.7 |

- **One process.** 120 games a second on a quiet machine, 70 to 95 on a busy one. A game's time splits about evenly between playing it (5.6 ms) and learning from it (5.8 ms). The profile of 60 games, which inflates Python calls, shows the learner at 38% (the trace update of the 5 by 196 by 80 hidden weights, most of it) and self-play at 61% (the fast move generator 25%, encoding and the network 15%).
- **Workers do not pay yet.** The replay is serial: with 8 workers the games cost 0.9 ms of each game of a round and the replay 6.6 ms, so the learner limits the run to about 130 games a second. The path works, is tested, and gives the same weights; it is not the default. If it ever must pay, the next step is a learner that keeps the trace as a history of factors and multiplies it out, which should halve the replay (an estimate, not built).
- **For BG-55.** Plan on 80 to 100 games a second in one process, since games grow longer as the network learns: 100,000 games take 17 to 21 minutes, 300,000 about 50 to 63, a million about 3 hours, plus about 5 seconds for each evaluation (60 evaluations, 5 minutes, for 300,000 games with 5,000 between).

## How it is tested

- **The gradient, the flip and the update**: the three proofs above, the flip against `Probabilities.flipped()`, the learner's forward pass equal to the network's to the last bit.
- **Self-play**: finished and won, valid inputs, reproducible to the bit, the same games as the arena's, a double opening rolled again, an endless game refused.
- **The run**: the same seed twice gives the same weights and another seed does not; resume equals an uninterrupted run, with rounds of 1 and 2, and after a stop; two worker processes equal one; a game given up teaches nothing; the curve is appended once for each evaluation; a failed write leaves the earlier checkpoint; the refusals of a resume (no checkpoint, a float32 model, another algorithm, a corrupt file); options that cut a round; the speed on a scripted clock.
- **A tiny run** (100 games, about 2 seconds): the weights change, and the network values the position just before a game is won (the winner on roll) above the one before it (the loser on roll) by at least 0.02 more than at the start, over 30 fresh games.
- **The command**: a new run, a resume, a tuned resume, usage errors that leave nothing behind, the stop (exit 130), the Ctrl-C handler through a real signal.
- **The package**: its three runtime dependencies, that the server's dependency closure in `uv.lock` and the Docker context leave it out, and the import contracts: only the training package and `backgammon_ai.td` import numpy, only the training imports the arena, nothing imports the training package, which knows neither the protocol nor the web and database stacks. The package is at 100% line and branch coverage.

## For the next tickets

- **The campaign (BG-55, done: see the [champion](12-td-champion.md))**: `backgammon-train runs/champion-s1 --games 300000 --seed 1 --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400` with the recipe above, unchanged, in 54 minutes at 94.7 games a second; it was ahead of PubEval from 20,000 games on and needed no tuning.
- **The model** is in `weights.npz` and `manifest.json` of the run's folder, in float64; the champion is stored in float32 (`load_model`, then `save_model(Model(network, provenance, dtype="float32"), folder)`). The manifest's provenance holds the run's id, the games, the seed and the settings (`algorithm`, `hidden_units`, `initial_scale`, `trace_decay`, `rate_start`, `rate_end`, `planned_games`, `round_size`).
- **The gate (BG-55, built)** plays the same duplicate series of the arena, through `evaluate_against_pubeval` and its sibling `evaluate_against_network`, over 10,000 games; `backgammon-gate` and `backgammon-promote` are in the [champion](12-td-champion.md) page.
- **BLAS threads**: with several workers on Linux, numpy's OpenBLAS may use several threads for a batch; limit it to one in the workers if a benchmark shows oversubscription. None showed on macOS.
- **The nightly run** (`.github/workflows/e2e.yml`, one job per package) does not list `backend/training` for its property run; the owner decides whether it should.
