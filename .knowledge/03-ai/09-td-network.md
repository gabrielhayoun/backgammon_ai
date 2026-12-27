# TD Network

The TD-Gammon network is the M4 rung of the [bot ladder](03-bot-ladder.md): a neural network that learns to value positions by playing against itself, and plays through the [n-ply search](08-search.md). This page describes what the bots need to use it, which BG-53 built in `backgammon_ai.td`: how a position becomes the network's 196 inputs, what the network computes, what its five outputs mean and how they become the search's equity, how a model travels in two files, and the evaluator the search plays on. Training it is the [TD training](11-td-training.md)'s, BG-54's, in a package of its own that the server never installs; gating it and committing the first champion is the [champion](12-td-champion.md)'s, BG-55's. The decisions are recorded in ADR-013, `.knowledge/artifacts/architecture/ADR-013-numpy-td-training.md`, and the design in the BG-53 spec, `.knowledge/artifacts/tickets/BG-53/spec.md`.

## Using it

The first trained network, the champion, is committed in the package (BG-55: see the [champion](12-td-champion.md)) and loads in one call. A network drawn from a seed stands in for it in the tests that need no strength and in the benchmark.

```python
from pathlib import Path

from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import (
    Model,
    Provenance,
    TDEvaluator,
    load_champion,
    random_network,
    save_model,
    td_policy,
)

champion = load_champion()  # the committed one, with the summary of the gate it passed
greedy = SearchPolicy(TDEvaluator(champion.network), plies=0)
bot = td_policy(1)  # the same search, on the champion loaded once per process (BG-56)

network = random_network(seed=53)  # untrained: every weight drawn in [-0.1, 0.1]
save_model(Model(network, Provenance("seeded", games=0, seed=53)), Path("model"))

evaluator = TDEvaluator.from_folder(Path("model"))  # loads and checks it, once
own = SearchPolicy(evaluator, plies=1)  # the search takes it unchanged

values = evaluator.evaluate(positions)  # the side on roll's cubeless equity, -3..+3
chances = evaluator.probabilities(positions)  # win, gammons and backgammons
```

`backgammon_ai.td` is the only part of the AI package that imports numpy. The package root and `backgammon_ai.evaluators` leave it out, so the bots that do not use the network, the arena's among them, never load numpy; an import contract enforces it, and a test checks it in a fresh interpreter.

## From a position to an equity

```mermaid
flowchart LR
    position["Position: the two sides' counts, the side on roll first"]
    inputs["196 inputs: Tesauro's encoding"]
    hidden["80 hidden sigmoid units"]
    raw["5 sigmoid outputs, raw"]
    clamped["5 chances, clamped"]
    equity["Cubeless equity, -3 to +3"]
    position --> inputs
    inputs --> hidden
    hidden --> raw
    raw --> clamped
    clamped --> equity
```

Everything is from the side on roll's point of view: the inputs describe the position as the side about to roll sees it, and the outputs are that side's chances. One network therefore plays both colours, and a value for the other side is the same chances flipped.

## The encoding

`encode(position)` returns 196 numbers, `encode_batch(positions)` a matrix with one row per position. The encoding is Gerald Tesauro's, named `tesauro-196-v1` in a model's manifest. The side on roll comes first, then its opponent, each in its own numbering (its point 1 is the last point before its tray), with 98 inputs each:

| Inputs of a side | What they count | Value |
|---|---|---|
| `4 (p - 1)` to `4 (p - 1) + 3`, for each point p from 1 to 24 | the checkers n on point p | 1 if n ≥ 1; 1 if n ≥ 2; 1 if n ≥ 3; (n − 3) / 2 if n > 3, else 0 |
| 96 | the checkers on the bar | n / 2 |
| 97 | the checkers borne off | n / 15 |

The side on roll's inputs are 0 to 97 and its opponent's 98 to 195. Tesauro's own network had 198 inputs: two more said whose turn it was. Here the perspective is always the side on roll, so those two would never change, and they are dropped. With the other side on roll the inputs are the same two halves, swapped.

A point of 7 checkers gives `1, 1, 1, 2`; a point of 15, `1, 1, 1, 6`; 3 checkers on the bar, 1.5; 12 checkers off, 0.8. The counts are read as bytes and every unit of a batch is computed at once: a prototype found this 3.2 times faster than converting the counts' tuples. A count may be anything from 0 to 255, the search's limit, so the positions of smaller variants encode by the same rule, though a network trained on standard games values only standard positions well.

### The starting position

The ticket's manual check: the starting position's inputs, read against Tesauro's description. The side on roll has 2 checkers on its 24-point, 5 on its 13-point, 3 on its 8-point and 5 on its 6-point, and so has its opponent, in its own numbering:

| Inputs | Side | Point | Checkers | Units |
|---|---|---|---|---|
| 20 to 23 | on roll | 6 | 5 | 1, 1, 1, 1 (the fourth is (5 − 3) / 2) |
| 28 to 30 | on roll | 8 | 3 | 1, 1, 1 |
| 48 to 51 | on roll | 13 | 5 | 1, 1, 1, 1 |
| 92, 93 | on roll | 24 | 2 | 1, 1 |
| 118 to 121 | opponent | 6 | 5 | 1, 1, 1, 1 |
| 126 to 128 | opponent | 8 | 3 | 1, 1, 1 |
| 146 to 149 | opponent | 13 | 5 | 1, 1, 1, 1 |
| 190, 191 | opponent | 24 | 2 | 1, 1 |

The other 170 inputs are 0: no checker is on the bar or borne off.

## The network

`TDNetwork` holds four arrays, oriented inputs by outputs: `hidden_weights` (196 × H), `hidden_biases` (H), `output_weights` (H × 5) and `output_biases` (5), with H = 80 hidden units for a new network (Tesauro's TD-Gammon 1.0 had 80 too). Its forward pass, over a batch:

`hidden = logistic(inputs @ hidden_weights + hidden_biases)`, then `outputs = logistic(hidden @ output_weights + output_biases)`

- **The logistic function**, `1 / (1 + exp(−z))`, is computed as `0.5 + 0.5 tanh(z / 2)`, which is the same function and never overflows, however large an activation grows.
- **float64 arithmetic.** The weights may be stored in float32, but the network computes in float64. A batch is one matrix product per layer, and BLAS may add up a row alone in another order than the same row in a batch, so a position's value can differ between batches by rounding. Measured on 21,600 positions of seeded games, each against the batch of 300 it came in: the worst difference was 1.1e-16, and two values in three were identical to the last bit. The search allows 1e-12 (BG-48); float32 arithmetic would have moved values by about 1e-7.
- **Read-only.** The network keeps read-only float64 copies of the arrays it is given, so its values cannot change behind an evaluator's back, and a pickled copy is rebuilt read-only too.
- **Raw outputs.** `forward` returns the outputs as the sigmoid units give them. `hidden_layer` and `output_layer` are public, for the learner's hand-written backward pass (BG-54).
- **Initial weights.** `random_network(seed, hidden_units=80, scale=0.1)` draws every parameter uniformly in [−0.1, 0.1] from numpy's `default_rng(seed)`: a learner's starting point, and the tests' stand-in for the champion.

## The outputs and the equity

The five outputs are the side on roll's chances, cubeless, each a cumulative one, as GNU Backgammon's are:

| Output | The chance that the side on roll... |
|---|---|
| `win` | wins, by any margin |
| `win_gammon` | wins a gammon or a backgammon |
| `win_backgammon` | wins a backgammon |
| `lose_gammon` | loses a gammon or a backgammon |
| `lose_backgammon` | loses a backgammon |

Its chance of losing is `1 − win`.

### The clamp

Five sigmoid units need not agree: a network may give a gammon more chances than a win. `clamp_outputs` takes each chance at most the one it is a kind of: a gammon at most a win, a backgammon at most a gammon, a gammon lost at most the loss (`1 − win`), a backgammon lost at most a gammon lost. Consistent outputs go through unchanged. The clamp lives between the network and its readers: the forward pass returns the raw outputs, which the learner must differentiate as they are, and `TDEvaluator` clamps them before anyone reads a chance or an equity.

### The equity

The equity is the search's scale (BG-47): the points per game the side on roll expects in a money game without the cube, from −3 to +3. A single game is worth 1 point, a gammon 2 and a backgammon 3, so the wins are worth `win + win_gammon + win_backgammon` (a backgammon counts in all three) and the losses `(1 − win) + lose_gammon + lose_backgammon`:

`equity = 2 win − 1 + win_gammon + win_backgammon − lose_gammon − lose_backgammon`

| Chances (win, win gammon, win backgammon, lose gammon, lose backgammon) | Equity |
|---|---|
| 1, 0, 0, 0, 0: a certain single game | +1 |
| 1, 1, 0, 0, 0: a certain gammon | +2 |
| 1, 1, 1, 0, 0: a certain backgammon | +3 |
| 0.5, 0, 0, 0, 0: an even game without gammons | 0 |
| 0.75, 0.25, 0, 0, 0 | +0.75 |
| 0, 0, 0, 1, 1: a certain backgammon lost | −3 |

`equities` computes it for a batch and `Probabilities.equity` for one position, term by term in the same order, so the two agree to the last bit, and the evaluator's values are its probabilities' equities exactly.

### Probabilities

`Probabilities(win, win_gammon, win_backgammon, lose_gammon, lose_backgammon)` is a frozen value that refuses chances outside [0, 1] or that contradict each other. `flipped()` gives the same chances for the other side: its win is this loss, its gammons won are the gammons lost here. BG-64 needs it to show White's chances when Black is on roll, and BG-58 to judge a take from the doubled side. `1 − win` is rounded once, so flipping twice gives the chances back up to that rounding.

## The model files

A model is a folder of two files, in format `backgammon-td-network`, version 1 or 2:

- **`weights.npz`**: an uncompressed ZIP archive of the four arrays, `hidden_weights`, `hidden_biases`, `output_weights` and `output_biases`, each a `.npy` member, in the model's dtype. Every member carries the same date, mode and system, so the same weights always give the same bytes, and so the same SHA-256, whenever and wherever they are written. numpy's own `np.savez` stamps the time of writing into the archive, which would give every save a new hash.
- **`manifest.json`**: what the loader needs to read the weights, and where they come from. Version 1 has seven fields; version 2 adds one, `gating`, after them (below). The seeded stand-in's, of version 1:

```json
{
  "format": "backgammon-td-network",
  "format_version": 1,
  "encoding": "tesauro-196-v1",
  "dtype": "float32",
  "shapes": {
    "hidden_weights": [
      196,
      80
    ],
    "hidden_biases": [
      80
    ],
    "output_weights": [
      80,
      5
    ],
    "output_biases": [
      5
    ]
  },
  "weights_sha256": "3e842e76ec31bd30731343e9af930248e09ba8e0985b96642f2abe494728f8cc",
  "provenance": {
    "run_id": "seeded-test-model",
    "games": 0,
    "seed": 53,
    "hyperparameters": {
      "initial_scale": 0.1
    }
  }
}
```

`save_model(model, folder)` writes the weights, then the manifest, and returns the weights' SHA-256; `load_model(folder)` returns a `Model`: the network (in float64), its `Provenance`, its dtype and its gating summary, if it has one. `weights_digest(model)` gives the hash `save_model` would write, and `stored_network(model)` the network as the file holds it (rounded to float32 for a float32 model), both without writing: the gate plays that network, and names the file by that hash.

- **The dtype.** A champion is stored in float32: 65,638 bytes for the weights, the blueprint's "about 65 KB", far under the 500 KB limit of the repository's large-file hook. A learner's checkpoints may be stored in float64, 130,298 bytes, so that a run resumed from one continues exactly (BG-54). float32 to float64 and back is exact, so a champion saved again is byte for byte the same file.
- **The provenance**: the run's id, the self-play games the weights learned from, the run's seed, and its hyperparameters (flags, finite numbers or texts, by name), which the learner fills.
- **A hidden layer of another size** is read from the shapes, so a training campaign may try one without a new format.
- **The gating summary** (format 2, BG-55). A model written with a `GatingSummary` is of version 2, and a model without one is still version 1, byte for byte as before: a learner's checkpoints stay version 1, a champion is version 2. The summary is the gate's report in a few fields:

```json
  "gating": {
    "opponent": "pubeval",
    "opponent_sha256": null,
    "games": 10000,
    "seed": 0,
    "points_per_game": 0.25,
    "points_low": 0.2,
    "points_high": 0.3,
    "win_rate": 0.56,
    "gammons": 1000,
    "backgammons": 30,
    "commit": "0123456789abcdef0123456789abcdef01234567"
  }
```

  The opponent is `pubeval` or the `champion` that reigned, whose weights' SHA-256 the summary then names; the interval is the 95% one over the pairs of games. The loader checks the summary's shape and ranges, not that it was a pass: it reads models, and the gate decides. `load_champion(folder)` loads the committed champion and refuses a model with no summary.

### What the loader refuses

The loader refuses anything it does not understand, before it computes a value, and never unpickles:

| The files | Error |
|---|---|
| a missing file, a manifest that is not JSON or not an object, not a TD network's (`format`) | `ModelFormatError` |
| a format version other than 1 or 2, checked before any other field | `ModelVersionError` |
| a field missing, an extra one (a `gating` in version 1 is one; version 2 without it is a missing one), an unknown encoding or dtype, a provenance, a gating summary or a hash of the wrong form | `ModelFormatError` |
| shapes that make no 196-H-5 network | `ModelShapeError` |
| weights whose SHA-256 is not the manifest's | `ModelChecksumError` |
| an archive that is not ZIP, or does not hold exactly the four arrays, in the manifest's dtype, of finite numbers; a member that is not an array or holds objects | `ModelFormatError` |
| an array whose shape is not the manifest's | `ModelShapeError` |

All four are `ModelFileError`s, a branch of the AI package's `AiError`. A network with other inputs gets a new encoding id and a new format version; a new field gets a new format version, which the loader then reads beside the old ones: the gate's summary did, with version 2. Nothing changes silently.

## The evaluator

`TDEvaluator(network)` implements the search's `Evaluator`. For a batch it encodes every position, runs the network once, clamps the outputs, and returns the equities as Python floats; `probabilities` returns the clamped outputs as `Probabilities`. It holds only its network, so it keeps no state between calls, and it pickles with its arrays, about 130 KB in float64, so a worker of the process pool needs no file (ADR-012). `TDEvaluator.from_folder(folder)` loads a model once, when the evaluator is built, so a missing or corrupt model fails then, never at a decision.

The search takes it unchanged: on seeded decisions the fast search on the network gives the reference search's values within 1e-12, and a 1-ply search bot on the seeded network plays whole games against the random bot, every play legal, in-process and in a spawned worker.

## Speed

`make bench-search` ends with the evaluators' speed: every unfinished position the workload's plays lead to, valued by the heuristic evaluator and by the network in batches of 300, about a chance node's batch at the last ply, and by the network one position at a time. The network is the seeded one: any weights cost the same arithmetic. Recorded on 2026-12-25 on an Apple M4 Max (numpy's Accelerate), with `make bench-search ARGS="--games 60 --every 0"`:

```text
Search benchmark: CPython 3.13.15, macOS-27.2.1 on arm64; load average 4.8
Workload: 2,442 decisions with a choice from 60 games of the 0-ply bot (seed 2026), no 2 plies; the heuristic evaluator

Evaluators: the unfinished positions the workload's plays lead to; the TD network drawn from seed 53, untrained

evaluator  batch  positions  positions/s  us/position
heuristic    300     40,314      160,945          6.2
td             1     40,314       45,171         22.1
td           300     40,314    1,124,826          0.9
```

(The search table, printed between the header and the evaluators, is the [n-ply search](08-search.md)'s.)

- **Batches pay.** In batches of 300 the network values 1.1 million positions a second, 25 times as many as one at a time, where numpy's fixed cost per call dominates (22 µs a position, slower than the heuristic), and 7 times as many as the heuristic evaluator.
- **The network is not a search's cost.** A 1-ply decision values about 2,250 positions in 7.5 calls: about 2 ms of the network, where the heuristic's evaluation takes about 14 ms of a 17 ms decision. With the network, the move generator and the search's own bookkeeping become most of a decision, as BG-56's benchmark shows: the champion's 1-ply decision takes 8 ms, and the search page has its rows (see the [n-ply search](08-search.md)).
- **Importing** `backgammon_ai.td`, numpy included, takes about 70 ms, which the bots that do not use the network never pay.
- **Pickling.** A `SearchPolicy` on the network pickles into 129,823 bytes, and a round trip takes about 30 µs in-process, against milliseconds for a decision. Through a real one-worker pool the arrays add 24 µs to a round trip of 0.27 ms at 0 plies, which is why the arena's TD bots stay plain search policies (BG-56, Q003). The server's seats are the exception, `ChampionPolicy` values whose workers load the champion once at their start (BG-63, Q004).

## Other inputs and a second layer (BG-87)

Everything above describes the champion's network, 196-80-5 on Tesauro's encoding, and it is unchanged. `TDNetwork` also takes any number of inputs and hidden units and an optional second hidden layer, a `TDEvaluator` takes the name of the encoding its network reads (`tesauro-196-v1` by default, or `expert-v1`, 229 inputs), and a model's manifest records both in a third format version, written only for models that are not Tesauro's encoding with one hidden layer. The [TD variants](19-td-variants.md) page has the inputs, the shapes and the names.

## How it is tested

- **The encoding**: hand-written vectors for the starting position, a checker on the bar, a point of 7 and a bear-off; every unit boundary (0 to 5 and 15 checkers on a point), the bar and the tray for 0 to 15 checkers, and the input each lone checker lights. Properties on drawn positions of any variant: 196 finite inputs equal to a pure-Python reference written from Tesauro's description; binary units that never rise and a fourth unit only above three checkers; inputs that count every checker and decode back to the position; standard positions within their ranges; the halves swap with the other side on roll; the colours do not matter; a batch is its rows; counts outside 0 to 255 refused.
- **The network**: the forward pass against a pure-Python reference that runs it neuron by neuron with `math.exp`, on random networks of 1 to 8 hidden units and on the seeded 80-unit one, within 1e-12 (the ticket asks for 1e-6); a row of a batch equals the row alone within 1e-12; huge activations saturate without a warning; the shapes and the finiteness checked, the arrays copied and read-only, a pickled network read-only too; `random_network` reproducible and within its scale.
- **The outputs**: the clamp on each constraint it enforces, consistent outputs unchanged, and clamped outputs always consistent; the equity of each certain result, and the batch equity equal to the probabilities' to the last bit; `Probabilities`' checks and its flip.
- **The files**: the round trip in float32 (the weights rounded once) and in float64 (exact); the files' contents; the same model always the same bytes; the stand-in's size; every refusal of the table above, each with its error and message; format 2: a gated model written as version 2 and an ungated one as version 1, both read, the summary's every refusal, and the digest and the stored network against what saving and loading give.
- **The evaluator**: values within −3..+3 as floats, equal to the probabilities' equities; the same value in any batch, shuffled or alone, within 1e-12; no state between calls; loaded once from a folder; pickled; the search's reference check and a whole game against the random bot; a spawned worker deciding as the policy does in-process.
- **The imports**: in a fresh interpreter, importing the package root, the search, the evaluators and the arena leaves numpy unimported.
- **The benchmark**: its one-game smoke run prints the evaluator table.

## For the next tickets

- **The learner (BG-54, built: see [TD training](11-td-training.md))** trains this network in this format:
  - inputs and outputs are the side on roll's, so after a move the next position's outputs are the opponent's; the mover's target is their flip: `1 − win` for the win, the gammons lost for the gammons won and the other way round;
  - the forward pass's raw outputs are what it differentiates, with `logistic'(z) = s (1 − s)`; `hidden_layer` and `output_layer` give the activations its backward pass needs;
  - `TDNetwork` is read-only: the learner keeps its own float64 arrays, and builds a `TDNetwork` to evaluate or save; `random_network(seed)` gives its starting weights;
  - checkpoints in float64 resume exactly; the champion is stored in float32;
  - `Provenance` takes plain Python values: a numpy integer for the games is refused, since JSON cannot write it;
  - the training package declares numpy itself, and joins the import contract that names numpy's allowed importers.
- **The gate and the champion (BG-55, built: see the [champion](12-td-champion.md))**: the same weights always give the same SHA-256, so a gating report names its candidate by the hash of its `weights.npz`; the gate's summary is in the manifest, which is of format version 2, and the loader reads 1 and 2.
- **The TD bots (BG-56, built: see the [bot ladder](03-bot-ladder.md))**: `td_policy(plies, top_k=..., budget=...)` is `SearchPolicy(TDEvaluator(load_champion().network), ...)` with the champion loaded once per process by `champion_evaluator()`, which the arena's per-unit builds share. A pickled bot carries its arrays to the worker with each decision, measured at 24 µs a decision, and stays so. On Linux, numpy's OpenBLAS may use several threads for a batch, and a pool of one process per core would then oversubscribe the machine: limit BLAS to one thread in the workers if the benchmark shows it.
- **The cube strategy (BG-58)** reads `TDEvaluator.probabilities` through a `CubePlayer`, as `Chances`, a numpy-free twin of `Probabilities` that it can build by hand in its tests, with the gammons bounded; the doubled side's chances are `flipped()`. The TD bots are built with it (see the [cube strategy](14-cube-strategy.md)).
- **Position analysis (BG-64, built)** evaluates a page of replay frames in one `probabilities` call: the server's `TDPositionAnalyser` (in `backgammon_server.infrastructure.analysis`) builds a `Position(on_roll counts, opponent counts)` for each distinct position of the page, takes the champion's `Probabilities` for the side on roll, and flips them (`flipped()`) for the other side, so each frame carries both sides' chances and equities from one evaluation. It runs in a worker thread, and the champion is the process's one, from `champion_evaluator()`. What it measured, on this machine: the network values 400 positions in 0.6 ms (0.3 ms for 200), and a 400-frame replay is analysed end to end in about 1.3 ms, 198 of its frames being distinct positions. The values are the network's: cubeless, for a single game, the position before the roll whatever dice a frame shows, and exact (1 and 0) for the end of a game, which the server reads from the match's events and never asks the network. The replay viewer draws them (BG-70: the chance of a win as a line, the chance of a gammon or better as a band, under the board, with the words "the TD network's estimate for a single game, without the cube"; see `frontend/README.md`, "Replay viewer"). The REST page (`.knowledge/02-protocol/04-rest-api.md`, "The replay") describes the field; the champion's value of the start position is 0.516 for the side on roll, an equity of +0.048.
