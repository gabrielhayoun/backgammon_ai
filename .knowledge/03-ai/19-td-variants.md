# TD Variants

The champion beside models that differ from it in one stated way. BG-87 added what a stronger TD-Gammon has and the champion lacks: hand-crafted inputs, wider networks and a second hidden layer, each as a model of its own, with a name that says how it differs. The champion, its files and its bots are untouched. This page is the reference for the inputs, the architectures, the speed, and how to train, gate and promote a variant; BG-88 ran the full campaign, and its verdict is in [TD Variants Results](20-td-variants-results.md). The decision is ADR-019 (`.knowledge/artifacts/architecture/ADR-019-td-model-variants.md`).

## The models

| Name | Encoding | Hidden layers | What differs from the champion |
|---|---|---|---|
| `td-raw-80` | `tesauro-196-v1` | 80 | nothing: an alias of the champion, whose folder stays `champion/` |
| `td-raw-160` | `tesauro-196-v1` | 160 | the width |
| `td-expert-80` | `expert-v1` | 80 | the inputs |
| `td-expert-160` | `expert-v1` | 160 | the inputs and the width |
| `td-expert-deep` | `expert-v1` | 128, then 64 | the inputs and a second hidden layer |

A named model lives in `backend/ai/src/backgammon_ai/models/<name>/`, beside `champion/`. A name is `td-` and lower-case words and digits joined by hyphens, and never ends like a bot (`-0ply`, `-1ply`, `-2ply`, `-baseline`). The four variants are trained and committed (BG-88, [TD Variants Results](20-td-variants-results.md)); a variant's folder holds the weights in float32, its manifest and the report of the gate it passed. Each has three arena bots, `td-expert-80-0ply`, `td-expert-80-1ply` and `td-expert-80-2ply`, shown as "TD Expert 80, 1-ply", registered whenever the folder holds a manifest; `td-raw-80-0ply` and its siblings exist today and play as `td-0ply`, `td-1ply` and `td-2ply`.

## The expert inputs

`expert-v1` has 229 inputs: the 196 of Tesauro's encoding, bit for bit (see [TD Network](09-td-network.md)), then 33 more. All are from the point of view of the side on roll: its 15 first, then its opponent's 15, each in that side's own numbering (point 1 is its ace point, 24 the opponent's ace point, 25 the bar), then the 3 shared ones. Swapping the two sides swaps the two blocks; the shared ones follow. Every value is about 0 to 1 (the race lead is -1 to 1), so the inputs have one size.

**Words.** A *blot* is a point with one checker. A *made point* has two or more. An *anchor* is a made point in the opponent's home board (its points 19 to 24). A *prime* is made points side by side, which a checker cannot jump when it is six long. A *pip* is one step of a checker; the *pip count* is how many a side needs to bring everything home.

### The 15 inputs of each side

| Input | Definition | Scale | Range |
|---|---|---|---|
| `pips` | pips the side needs to bear off every checker (a checker on the bar counts 25) | over 200 | 0 to 1.875 |
| `blots` | blots on the board, at most 4 | over 4 | 0 to 1 |
| `exposure` | the share of the opponent's 36 rolls that hit at least one of its blots | a share | 0 to 1 |
| `escapes` | the share of its own 36 rolls that take its rearmost checker past the opponent's made points in front of it, in the opponent's home and outer boards (its points 13 to 24); 1 when there are none to pass | a share | 0 to 1 |
| `prime` | the longest run of made points side by side, at most 6 | over 6 | 0 to 1 |
| `home_points` | made points among its points 1 to 6 | over 6 | 0 to 1 |
| `anchors` | made points among the opponent's home board, its points 19 to 24 | over 6 | 0 to 1 |
| `advanced_anchor` | 1 if it holds the opponent's 4-point or 5-point (its points 21 and 20) | 0 or 1 | 0 to 1 |
| `back` | checkers in the opponent's home board, or on the bar | over 15 | 0 to 1 |
| `home` | checkers on its points 1 to 6 | over 15 | 0 to 1 |
| `spares` | checkers beyond two on made points | over 13 | 0 to 1 |
| `stack` | checkers on its fullest point | over 15 | 0 to 1 |
| `made_points` | points with two or more checkers | over 7 | 0 to 1 |
| `rearmost` | its rearmost point, the bar being 25 | over 25 | 0 to 1 |
| `crossovers` | board quarters its checkers still have to cross, summed (home is 1, the far quarter and the bar 4) | over 60 | 0 to 1 |

The side not on roll's `exposure` and `escapes` are the answers to "if that side's opponent, or that side, rolled now"; the network learns what to make of them.

### The 3 shared inputs

| Input | Definition | Range |
|---|---|---|
| `contact` | 1 while the sides' rearmost checkers have not passed each other, so that a hit is still possible; 0 in a race | 0 or 1 |
| `race_lead` | the opponent's pips minus the side on roll's, over 100, kept between -1 and 1 | -1 to 1 |
| `pip_ratio` | the side on roll's pips over both sides' pips; 0.5 when level | 0 to 1 |

### How the shots and the escapes are counted

They are counted by the rules, over the 36 rolls, with blocked points respected: a roll *hits* when some play puts a checker on a blot, with one die, with both dice through an open point, or with a double in up to four steps; a checker on the bar must enter first (one on the bar: one die enters and the other is played freely; two or more: the dice enter and nothing else moves). A roll *escapes* when the rearmost checker can reach a point past every made point it must pass, by the same paths. A position becomes one bit mask for each point, and a die is a shift of the mask, so the 21 distinct rolls of a batch of positions are handled together, with no Python loop for a position or a roll.

How exact is it? The test `test_td_expert_engine.py` plays every roll of seeded positions through the engine's `legal_plays` and compares, 1,000 side-views at a time:

| Positions | Side-views compared | Escapes that differ | Exposure that differs | Exposure below the engine's |
|---|---|---|---|---|
| greedy games (a heuristic player on both sides) | 6,000 | 0 | 6 (0.10%) | 0 |
| random games (wilder positions: more hits, bars, bear-offs) | 6,000 | 0 | 41 (0.68%) | 0 |

Escapes agree exactly. Exposure differs on one rule, which the count does not model: a player must use both dice when any play can, so a hit with one die is illegal when the other die can then not be played and another play uses both (a 1-5 from a position where the 5 is playable only on the back checkers). The fast count says "hit" and the engine says "no", and never the other way, so it can only over-count, on the rare positions that need that rule.

## The architectures

`TDNetwork` takes any number of inputs and hidden units, and an optional second hidden layer, with the same five logistic outputs and float64 arithmetic:

```text
hidden = logistic(inputs @ hidden_weights + hidden_biases)
deeper = logistic(hidden @ second_weights + second_biases)        (only with a second layer)
outputs = logistic(deeper @ output_weights + output_biases)
```

| Model | Shape | Parameters |
|---|---|---|
| `td-raw-80` (the champion) | 196-80-5 | 16,165 |
| `td-raw-160` | 196-160-5 | 32,325 |
| `td-expert-80` | 229-80-5 | 18,805 |
| `td-expert-160` | 229-160-5 | 37,605 |
| `td-expert-deep` | 229-128-64-5 | 38,021 |

The learner's backward pass is written by hand for both shapes. With `h1 = s(x W1 + b1)`, `h2 = s(h1 W2 + b2)` and `o = s(h2 W3 + b3)`, the signal that reaches the second layer is the one the first layer had in the network of one, and the signal that reaches the first is its propagation through `W2`; each trace keeps the same flip for the other side's moves. The proof is the one of [TD Training](11-td-training.md), extended: finite differences on every parameter of a two-layer network and of the expert inputs, a worked game, and the independent learner that replays a game with plain loops and numeric gradients. The champion's forward pass is the original arithmetic to the last bit (a test compares it with the formula), and a run that was started before BG-87 resumes and ends on the same weights.

The model files get a third manifest version: `layers` (`[229, 128, 64, 5]`) beside the encoding, written only for a model that is not Tesauro's encoding with one hidden layer, so the champion's format 2 and every checkpoint of format 1 are unchanged and read as before. A network with a second layer has six arrays in its `weights.npz`.

## Speed

The encoding runs for every candidate position, thousands for each game, so it was made fast, and it was measured against the raw one on 1,382 positions of greedy games, on an Apple M4 Max, a batch at a time (a decision encodes the children of one position: about 20 to 30):

| Batch | Raw encoding | Expert encoding | Expert, microseconds a position |
|---|---|---|---|
| 1 | 116,000 positions a second | 7,100 | 141 |
| 8 | 683,000 | 45,000 | 22 |
| 24 | 1,269,000 | 98,000 | 10.2 |
| 60 | 1,717,000 | 173,000 | 5.8 |

So the inputs cost about 10 microseconds a position, 10 to 15 times the raw encoding, while counting the same rolls through the engine's `legal_plays` takes about 1.8 milliseconds a position (both sides, hits and escapes), some 180 times as long. Training is slower for the network too, and the early games of an expert network are longer. The smoke trainings (one process, `nice -n 10`, a machine shared with another job, seed 1, 2,000 games, recorded by `backgammon-train`):

| Model | Games a second | Moves a game | Moves a second |
|---|---|---|---|
| `td-raw-80` (the champion's shape) | 100.7 | 44.9 | 4,520 |
| `td-raw-160` | 81.1 | 45.0 | 3,650 |
| `td-expert-80` | 43.0 | 61.4 | 2,640 |
| `td-expert-160` | 36.8 | 57.5 | 2,120 |
| `td-expert-deep` | 33.2 | 63.3 | 2,100 |

At those speeds 300,000 games take about 1 hour for `td-raw-160`, 2 hours for `td-expert-80`, and 2.5 hours for `td-expert-160` and `td-expert-deep`, if games keep this length; the champion's own campaign took about an hour at the same speed as `td-raw-80`.

## Smoke trainings

BG-87 trains each new shape for 2,000 games, only to show that it learns and to measure its speed; no weights are committed. The learning curve is each model's points per game against PubEval in 200 duplicate-dice games (seed 1, 95% interval), at the start, after 1,000 and after 2,000 games; the last two columns are 200-game checks of the final network, both at 0 plies, against PubEval (a gate of 200 games, seed 0) and against Random:

| Model | Start | After 1,000 | After 2,000 | Against PubEval, 200 games | Against Random, 200 games |
|---|---|---|---|---|---|
| `td-raw-80` (reference) | -2.35 | -1.79 | -1.54 | -1.64 [-1.76, -1.51] | +0.25 [+0.10, +0.39] |
| `td-raw-160` | -2.66 | -1.76 | -1.63 | -1.64 [-1.75, -1.52] | -0.01 [-0.16, +0.15] |
| `td-expert-80` | -2.37 | -0.36 | +0.06 | -0.12 [-0.32, +0.08] | +2.38 [+2.28, +2.48] |
| `td-expert-160` | -2.41 | -0.09 | -0.26 | -0.25 [-0.42, -0.08] | +2.45 [+2.36, +2.55] |
| `td-expert-deep` | -2.39 | -1.33 | -0.52 | -0.64 [-0.82, -0.45] | +2.48 [+2.39, +2.57] |

Every shape learns, and the expert inputs learn much faster: after 2,000 games `td-expert-80` is level with PubEval and wins 99% of its games against Random, where the raw networks of the same age are at about -1.6 and near even against Random. That is a first look at 2,000 games from one seed, not a verdict: the champion needed 300,000 games to beat PubEval with 95% confidence, and BG-88 gives the variants the same.

## Train, gate and promote a variant

```bash
# train: the champion's settings, one thing different
uv run backgammon-train runs/expert-80 --games 300000 --seed 1 --encoding expert-v1 --hidden-layers 80
uv run backgammon-train runs/deep --games 300000 --seed 1 --encoding expert-v1 --hidden-layers 128,64
uv run backgammon-train runs/raw-160 --games 300000 --seed 1 --hidden-layers 160   # --hidden-units 160 is the same

# gate: against PubEval, or head to head against the champion or any model's folder
uv run backgammon-gate runs/expert-80 --opponent pubeval --seed 0
uv run backgammon-gate runs/expert-80 --opponent champion --seed 0
uv run backgammon-gate runs/expert-80 --opponent champion --champion runs/raw-160 --seed 0

# promote: into models/td-expert-80/, never into champion/
uv run backgammon-promote runs/expert-80 --name td-expert-80
```

A run's shape (encoding and layers) is fixed, like its seed; a run folder resumes with `--hidden-units` as before. `backgammon-gate` plays the candidate as it will ship, in float32, each network on its own encoding. `backgammon-promote --name` demands what promotion to the champion does (a passing report of 10,000 games or more, for these weights, the newest), but accepts a report against PubEval whether or not a champion reigns, and a report against a champion only if it is the one that reigns; the name must be a model's name, not the champion's alias `td-raw-80`, and a planned name must have its planned shape. Without `--name`, promotion to the champion is exactly as before. Neither command can change `champion/` for a named model.

## What BG-88 did

BG-88 ran the campaign this page prepared, so that only the variable under test changed ([TD Variants Results](20-td-variants-results.md) has the data and the verdict):

1. Trained `td-raw-160`, `td-expert-80`, `td-expert-160` and `td-expert-deep` for 300,000 games each, from seed 1, with the champion's schedule (λ 0.7, the rate falling from 0.1 to 0.01 over the 300,000 games, initial weights in ±0.1), two at a time under `nice`, with each learning curve against PubEval on the same dice.
2. Gated each at 10,000 duplicate-dice games against PubEval and against the champion, and the variants against each other.
3. Measured the speed of each at 0 and 1 ply.
4. Played a round-robin with the variants in the field and computed FIBS ratings.
5. Promoted each to its named folder (all four passed against PubEval).
6. Added the best ones to the server's catalogue as new bots beside the ladder.

The short answer: the hand-crafted inputs helped (+0.11 points a game over the raw inputs at equal or larger size); a wider network and a second hidden layer did not, at this training length.
