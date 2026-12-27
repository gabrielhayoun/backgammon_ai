# backgammon-training

The offline learner of the TD-Gammon network: TD(λ) self-play, in numpy. It teaches the 196-80-5 network of `backgammon_ai.td` by playing it against itself, and writes what it learns as model files that `backgammon_ai` reads. It is a tool of its own: nothing imports it, the server's image never installs it, and it knows neither the wire protocol nor the web and database stacks (import contracts enforce it, ADR-002, ADR-013).

It depends on `backgammon-engine` (the rules, the only source of them), `backgammon-ai` (the network, the search's position helpers and the arena's duplicate-dice series) and numpy.

## The command

```bash
# a new run: 100,000 games, a checkpoint and a point of the curve every 5,000
uv run backgammon-train runs/first --games 100000 --seed 1 \
    --checkpoint-every 5000 --evaluate-every 5000

# Ctrl-C stops it after its round with a checkpoint; this continues it, exactly
uv run backgammon-train runs/first --games 300000
```

A run lives in its folder (`runs/` is git-ignored): `weights.npz` and `manifest.json` (a float64 model with the run's provenance: id, games, seed and every setting), and `curve.csv` (points per game against PubEval, with its 95% interval, for each evaluation). `uv run backgammon-train --help` lists the flags.

## The gate and the promotion

```bash
# 10,000 duplicate-dice games against the champion (PubEval if none reigns), at 0 plies;
# writes runs/first/gating/gate-0001.json, exits 1 if the lower end of the interval is not above zero
uv run backgammon-gate runs/first --games 10000 --seed 0

# copies the candidate, as float32, into the AI package's models/champion/, only on a report
# that passed, names the weights it writes, played 10,000 games and is the newest
uv run backgammon-promote runs/first
```

The first champion was made with these commands (BG-55); see `.knowledge/03-ai/12-td-champion.md` for the report, the refusals and the history.

Variants (BG-87) are made with the same commands and a few more flags, and never replace the champion:

```bash
# the expert inputs (229) and two hidden layers; --hidden-layers 160 is --hidden-units 160
uv run backgammon-train runs/deep --games 300000 --seed 1 --encoding expert-v1 --hidden-layers 128,64

# head to head against any model's folder, each network on its own encoding
uv run backgammon-gate runs/deep --opponent champion --champion runs/raw-160 --games 10000

# writes models/td-expert-deep/ in the AI package, and leaves models/champion/ alone
uv run backgammon-promote runs/deep --name td-expert-deep
```

See `.knowledge/03-ai/19-td-variants.md` for the inputs, the names and the speeds.

## What it does

- **The learner**: TD(λ) with eligibility traces, λ = 0.7, a learning rate falling from 0.1 to 0.01 over the planned games, updating the weights after each move, with a hand-written backward pass proved by a finite-difference test, by a hand-worked game and by an independent learner.
- **The flip**: every value is for the side on roll; the target of a position is the flipped value of the next one (`flip_outputs`), or the actual result as a five-vector after the last move (`result_vector`): the one place where TD-Gammon learners usually go wrong, kept in one small tested module.
- **Self-play**: greedy at 0 plies on the engine's fast move generator, one batch through the network for each decision, seeded dice, one game depending on its weights and its index only.
- **Rounds and workers**: the games of a round are played on a frozen snapshot of the weights, by this process or by spawned workers, then replayed by the learner in order; the weights never depend on the number of workers. One process is the reference and, measured, about as fast.
- **Exact resume**: a run of 40 games and a run of 20 resumed to 40 end on the same weights, to the bit.
- **Speed**: about 120 games a second in one process on an Apple M4 Max when it is quiet, 70 to 95 when it is busy.

## Layout

| Module | Holds |
|---|---|
| `targets` | `flip_outputs`, `flip_rows`, `result_vector` |
| `weights` | `Weights`: the network's four arrays, writable |
| `learner` | `TDLearner` and `Traces`: the backward pass and TD(λ) |
| `selfplay` | `play_game`, `Trajectory`, `game_dice` |
| `settings` | `TrainingSettings`: λ, the rates and their schedule, the size, the seed |
| `evaluation` | `evaluate_against_pubeval` and `evaluate_against_network`: the curve's measure and the gate's games, in the arena |
| `gating_report` | `GatingReport`, `Contender` and the report's strict JSON and files |
| `gating` | `run_gate`, `passes` (the decision rule), `format_gate`, `current_commit` |
| `promotion` | `promote` and `check_promotion`: the four refusals |
| `campaign` | `TrainingRun`, `RunOptions`, `RunReport`: the folder, the rounds, the checkpoints |
| `cli` | `backgammon-train` |
| `gating_cli` | `backgammon-gate` and `backgammon-promote` |

See ADR-013 and the BG-54 spec in `.knowledge/artifacts/`, and `.knowledge/03-ai/11-td-training.md` for the design, the update rule, the speed and the measures.
