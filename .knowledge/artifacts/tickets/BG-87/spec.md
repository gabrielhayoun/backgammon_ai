# Spec: TD model variants: expert inputs, larger and deeper networks, named models

**File:** `.knowledge/artifacts/tickets/BG-87/spec.md`
**Task ID:** BG-87
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Build the machinery for TD models that differ from the champion in one stated way, and prove it learns (the owner's request: hand-crafted inputs and feature engineering in general, a more complicated network, added beside the existing models, with appropriate names):
  - **a second encoding, `expert-v1`**: the 196 raw inputs and 33 hand-crafted ones (Q001, Q002, Q003);
  - **networks of any size and with a second hidden layer**, and a learner whose hand-written backward pass covers both (Q004);
  - **model files that record the encoding and the layers**, format 3, with the champion's format 2 read unchanged (Q005);
  - **names and folders** for five models, and the training, gate and promotion commands that make them (Q006, Q007, Q008);
  - **arena bots** for every named model at 0, 1 and 2 plies (Q009);
  - **smoke trainings** of the four new shapes (Q010).
- **Problem.** The champion is TD-Gammon 1.0's recipe: Tesauro's raw inputs and 80 hidden units. Stronger programs add hand-crafted inputs, bigger networks and more. Nothing in the code can read, train, gate or play anything but a 196-input, one-layer network, and the champion's files and bots must not be disturbed.
- **Goals.** The machinery and its proofs, with the champion unchanged to the bit and old run folders resumable. Out of scope: the full trainings, the comparison and the server's catalogue (BG-88).

## Success Criteria

- **S001-EXPERT-ENCODING**: `expert-v1` makes 229 inputs: the raw block equal to `tesauro-196-v1`, then 15 for each side and 3 shared, each within its bounds; swapping the sides swaps the blocks (AC 2).
- **S002-ENGINE-AGREEMENT**: exposure and escapes agree with the engine's `legal_plays` over all 21 distinct rolls on seeded positions of real games: escapes exactly, exposure but for the rule that both dice must be played, with its rate and direction recorded (AC 3).
- **S003-NETWORKS**: `TDNetwork` takes any inputs and hidden units and an optional second hidden layer; the learner proves both shapes by finite differences on every parameter, a worked game and the independent learner; the champion's outputs are unchanged to the bit (AC 4).
- **S004-FILES**: manifest format 3 records the encoding and the layers; the champion's files are untouched and read as before; a checkpoint of the old shape is still format 1 (AC 5).
- **S005-COMMANDS**: `backgammon-train --encoding --hidden-layers` (`--hidden-units` an alias), `backgammon-gate` against any model, `backgammon-promote --name`, which never writes `champion/` (AC 6).
- **S006-NAMES-AND-BOTS**: the five names are fixed and each installed model has `-0ply`, `-1ply` and `-2ply` bots (AC 7).
- **S007-SMOKE**: each of the four new shapes trains for 2,000 games, learns, and has its speed recorded; no weights are committed (AC 8).
- **S008-QUALITY**: `make check` and `make docs` pass; ADR-019, the variants page and the tickets (BG-87, BG-88) are written.

## Requirements Analysis

**Functional Requirements**

- **F001-EXPERT** (`backgammon_ai.td.expert`): `encode_expert_batch(positions)`, `expert_features(counts)`, `shots_and_escapes(counts)`, `SIDE_FEATURES` and `SHARED_FEATURES` (Q001 to Q003).
- **F002-ENCODINGS** (`backgammon_ai.td.encodings`): `ENCODINGS`, `get_encoding`; `TDEvaluator(network, encoding)` checks that the network reads the encoding's inputs (Q001).
- **F003-NETWORK** (`backgammon_ai.td.network`): `TDNetwork(..., second_weights, second_biases)`, `inputs`, `layers`, `second_layer`; `random_network(hidden_layers=, inputs=)` (Q004).
- **F004-LEARNER** (`backgammon_training.weights`, `learner`): `Weights` of one or two layers, `forward_layers`, `Traces(second_units=)`, `TDLearner.accumulate_deep` (Q004).
- **F005-MODEL** (`backgammon_ai.td.model`): `Model.encoding`, `Model.format_version`, `LAYERED_FORMAT_VERSION`, `DEEP_ARRAY_NAMES`, the loader for version 3 (Q005).
- **F006-NAMES** (`backgammon_ai.model_names`): `PLANNED`, `check_model_name`, `model_folder`, `installed_models`, `bot_name`, `display_name`, without numpy (Q006).
- **F007-TRAINING** (`backgammon_training`): `TrainingSettings.second_units` and `encoding`, `play_game(..., encoding=)`, `evaluate_against_pubeval(..., encoding=)`, `evaluate_against_network(..., opponent_encoding=)`, the CLI's flags (Q007).
- **F008-PROMOTION** (`backgammon_training.promotion`, `gating_cli`): `promote(..., name=, models_folder=)`, `--name`, `--models`, `ModelNameError` (Q008).
- **F009-ARENA** (`backgammon_ai.arena.registry`): three `PolicyBot` entries for each installed model (Q009).

**Non-Functional Requirements**

- **N001-SPEED**: the expert encoding costs about 10 microseconds a position at a batch of 24, and its training games a second are recorded (Q002, Q010).
- **N002-CHAMPION-UNCHANGED**: the champion's weights file, manifest, outputs and bots, the one-layer learner's arithmetic and the server's catalogue do not change (Q004, Q005).
- **N003-NO-NUMPY-FOR-OTHERS**: the arena's registry reads the models' names without importing numpy (PY614; Q006, Q009).
- **N004-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings; the AI and training packages at their coverage gates.

**Dependencies**

- **D001-BG-53-TO-BG-56**: the network, the learner, the gate and the champion, and the TD bots.
- **D002-BG-88**: runs the campaign on this ticket's machinery and adds variants to the server's catalogue.

**Edge Cases**

- **E001-BAR**: a checker on the bar enters first; with several, the dice enter them and nothing else moves; a double enters what is there and plays the rest (Q003).
- **E002-NO-BLOCKADE**: with no made point to pass, every roll escapes (Q003).
- **E003-BEAR-OFF**: a position with a side's checkers all borne off or all home encodes without error; every value is within its bounds.
- **E004-OLD-RUN-FOLDER**: a run folder started before this ticket resumes with `--hidden-units`, on the same weights to the bit (Q007).
- **E005-WRONG-SHAPE**: an encoding that makes another number of inputs than the network reads is refused when the evaluator, the model or the game is built.
- **E006-CHAMPION-ALIAS**: `backgammon-promote --name td-raw-80` is refused: the champion's folder is written only by promotion to the champion (Q008).

**Out of Scope**

- Training the variants for 300,000 games, their comparison, ratings, and their place in the server's catalogue (BG-88); changing `.github/`; more than two hidden layers; modelling the rule that both dice must be played in the shot count (Q003).

## Technical Approach

- **Measured before designed.** The encoding's cost and its agreement with the engine were measured on positions of real games first; the escape definition changed once, because the literal one counted the opponent's anchor on the mover's ace point and gave no escape at the start (Q003).
- **The proofs come first.** The two-layer backward pass was written after its finite-difference test, the worked game and the reference learner, and the one-layer code path was left alone so that nothing existing moves.
- **Test first (Y415).** Each module has the tests that describe it; the shots and escapes have hand-counted positions and an engine comparison.

### Related ADRs

- `ADR-019` (new): the encodings, the architectures, the naming and how variants are compared.
- `ADR-013`: extended, not changed: the champion's network, files and learner are as ADR-013 says.

### Code Quality Considerations

- PY611 (vectorised), PY614 (numpy only in `backgammon_ai.td`), PY301 (frozen values), PY507 (`ModelNameError`), Y413 (doctests), Y414 (properties), Z400 (named constants for every scale and mask).

## Detailed Component Design

- **C001-EXPERT-FEATURES**: `expert_features(counts)` reads `(n, 2, 26)` byte counts: the pips, blots, runs of made points (a mask halved until empty), home points, anchors, the advanced anchor, back, home, spares, stack, made points, rearmost and crossovers by array arithmetic, and the exposure and escapes by `shots_and_escapes`.
- **C002-SHOTS-AND-ESCAPES**: for each side as mover, the target's blots, open points, the mover's occupied points, its bar count, its rearmost point and the first made point to pass become 64-bit masks (bit `k + 24` for the mover's point `k`, so that a checker that bears off has a bit). `_reach` shifts a landing mask by one die, two dice through the open point between, or three or four steps of a double, for the 21 rolls at once; a start has the bit if some path from it ends on a landing point. A roll hits when a start with a checker is reached; escapes when the rearmost point is reached with the landing set "open and before the first made point". Rows with checkers on the bar use closed forms for one, several and a double. `roll_outcomes` returns the per-roll booleans, which the tests read.
- **C003-NETWORK**: one frozen dataclass with six arrays, the last two `None` for one layer; `layers`, `inputs`, `hidden_layer`, `second_layer`, `output_layer`, `forward`; `random_network` draws the arrays in the order hidden weights, hidden biases, second weights, second biases, output weights, output biases, so a one-layer draw is what it was.
- **C004-LEARNER**: `accumulate_deep` adds, to each trace, the gradient of the five outputs: `S2 = (W3^T * slope) * h2 (1 - h2)`, `S1 = (S2 W2^T) * h1 (1 - h1)`; the traces of `W1, b1, W2, b2, W3, b3` are `x S1`, `S1`, `h1 S2`, `S2`, `h2 diag(slope)` and `diag(slope)`, each flipped for the other side's moves; `update` adds the second layer's `rate * delta . trace`.
- **C005-MODEL-V3**: the manifest has the version-1 fields and `layers` (`[inputs, hidden..., 5]`), and `gating` if the model has one; shapes are derived from `layers`, six names for two layers; the encoding's inputs must equal `layers[0]`.
- **C006-NAMES**: `model_names.py` holds the five `Variant`s, the name rule, the folder lookup (`td-raw-80` is `champion/`), the scan of installed models and the display names; it imports no numpy.
- **C007-CLI**: `--hidden-layers` parses one or two numbers; `--hidden-units` is its one-number form; both is an error; a resumed run checks the layers and the encoding against its own.
- **C008-PROMOTION**: `promote(..., name=...)` checks the name, refuses the alias, checks the planned shape, accepts a report against PubEval whether or not a champion reigns (and a report against a champion only if it reigns), and writes the three files into `models_folder/<name>`.

## Testing Strategy

- **U001-EXPERT** (`test_td_expert.py`): the 33 values of the start position by hand; hand-counted shots and escapes (a blot three pips away, blocked combinations, a full prime, a five-point prime, the bar with one and two checkers); the other inputs against a plain-Python reference (`ai_test_td.reference_expert`) on built and drawn positions; Hypothesis: bounds, the side swap, the raw block, the reference, a row of a batch is the row alone.
- **U002-ENGINE** (`test_td_expert_engine.py`): seeded greedy and random games, 1,000 side-views each; escapes equal, exposure never below the engine's and at least 99.5% (greedy) and 98.5% (random) equal; the known over-count pinned.
- **U003-NETWORK, U004-MODEL** (`test_td_network.py`, `test_td_model.py`): the three layers against a plain composition, the champion's arithmetic to the last bit, refusals, pickling; format 3 round trips for every shape and dtype, its fields and refusals, formats 1 and 2 unchanged, the committed champion's manifest and hash.
- **U005-LEARNER** (`test_gradient.py`, `test_learner.py`, `test_weights.py`): finite differences for shapes `(1,1)`, `(2,3)`, `(4,2)`, `(3,5)`, the expert inputs, a real position, saturation, zeros and a property; the worked game and a hand-computed second-layer bias; the independent learner for two layers, the expert inputs and a property.
- **U006-RUNS** (`test_settings.py`, `test_campaign.py`, `test_cli.py`, `test_selfplay.py`, `test_evaluation.py`): every shape trains, checkpoints, resumes to the bit; an old run folder resumes; the flags and their refusals.
- **U007-GATE-AND-PROMOTION** (`test_named_models.py`): a variant gated against PubEval and head to head; promoted to a name, `champion/` byte for byte unchanged; refusals of names, shapes, stale and failed reports.
- **U008-ARENA** (`test_model_names.py`, `test_arena_registry.py`, `test_llm_arena.py`): the names, the alias bots equal the ladder's, an unreadable model is a configuration error.
- **M001-SMOKE**: the four smoke trainings and the raw reference, below.

## Risk Assessment

- **R001-SPEED**: the inputs cost about 10 microseconds a position, so a training of 300,000 games takes about 2 to 2.5 hours for an expert network (Q002, Q010); BG-88 plans one or two runs at a time under `nice`.
- **R002-OVER-COUNT**: the shot count ignores the rule that both dice must be played (Q003); the network learns from the count as it is, and the measured rate is 0.1% of side-views in greedy games.
- **R003-SHARED-MACHINE**: the smoke trainings ran on a machine shared with another job; their speeds are lower bounds, the curves exact for their seeds.

## Open Questions

Every question is decided.

### Q001-THE-INPUTS

**Decision:** 33 inputs after the raw 196: 15 for each side (`pips`, `blots`, `exposure`, `escapes`, `prime`, `home_points`, `anchors`, `advanced_anchor`, `back`, `home`, `spares`, `stack`, `made_points`, `rearmost`, `crossovers`) and 3 shared (`contact`, `race_lead`, `pip_ratio`). The definitions and scales are the table of the variants page and `SIDE_FEATURES`.
**Rationale:** these are the measures strong programs and books use to describe a position: the race (pips, lead, ratio, crossovers), contact and the back checkers (`contact`, `back`, `anchors`, `advanced_anchor`, `escapes`, `rearmost`), danger (`blots`, `exposure`), structure (`prime`, `home_points`, `home`, `spares`, `stack`, `made_points`). Scales are the natural maxima (15 checkers, 6 points, 7 made points, 60 crossovers), or 200 pips and 4 blots, so every input is about 0 to 1; the lead is the pip difference over 100, clipped, and the ratio is symmetric. Timing and wastage, which the ticket names as options, are not included: timing needs a model of how many pips a side can play before it breaks its board, which the pips and crossovers already approximate for a network, and wastage only matters in the bear-off, where the raw inputs are enough.

### Q002-HOW-IT-IS-COMPUTED

**Decision:** the counted inputs by array arithmetic on the batch's counts; exposure and escapes by 64-bit masks over the 21 distinct rolls (weights 1 for a double, 2 for the others, over 36), a start's paths found by shifting the landing mask, rows with checkers on the bar by closed forms.
**Rationale (measured, 1,382 positions of greedy games, Apple M4 Max):** the raw encoding costs 0.8 microseconds a position at a batch of 24 and the expert one 10.2 (141 for a lone position, 5.8 at a batch of 60), about 8 of them for the features, half of those for the shots and escapes. The engine's `legal_plays` takes 1,824 microseconds a position for the same counts of both sides, 180 times as long. A decision encodes the children of one position, 20 to 30.

### Q003-WHAT-ESCAPES-MEANS

**Decision:** the rearmost checker (the bar first) escapes when a path reaches a point beyond the first made point of the opponent that lies in front of it in the opponent's home and outer boards (the mover's points 13 to 24); with no such point, every roll escapes. The count follows the rules for the bar, but not the rule that both dice must be played, nor the bear-off rule beyond the first move of a chain.
**Rationale:** the literal definition in the request, "past all of the opponent's made points in front of it", gave 0 escapes at the start of the game, since the opponent's anchor on the mover's ace point is a made point in front of every checker; points deeper than the outer board trap nothing. Landing points must be open: a first version let a checker land on the opponent's midpoint (made, but outside the barrier) and disagreed with the engine on 6-6, which the comparison found.
**Result (`test_td_expert_engine.py`, seeded, 500 positions both sides, and 6,000 side-views each in the larger runs):** escapes differ in 0 of 12,000 side-views. Exposure differs in 6 of 6,000 in greedy games (99.90% agreement) and 41 of 6,000 in random games (99.32%), always with the fast count above the engine's, because of the rule that both dice must be played (the pinned case: with a 1-5 the 1 hits, but then no 5 can be played, and the only legal play, 24-23-18, does not hit). Implementing the rule needs, for each one-die hit, whether the other die is playable afterwards and whether any play uses both dice; the measured rate did not justify it.

### Q004-ONE-NETWORK-CLASS

**Decision:** `TDNetwork` is extended, not subclassed: any inputs and hidden units, `second_weights` and `second_biases` optional, `layers` and `inputs` properties; the learner's `Weights` and `Traces` are extended the same way, with `accumulate_deep` beside `accumulate`.
**Rationale:** one class keeps one path through the evaluator, the loader and the learner; the one-layer code is untouched, so the champion's outputs and every training run are bit for bit what they were (the tests compare the champion's forward pass with the original formula, and a resumed run with an uninterrupted one). The weak point of a deep network is a learning one (the smoke training shows `td-expert-deep` learning more slowly than the one-layer expert networks over 2,000 games), not a code one.

### Q005-MANIFEST-FORMAT-3

**Decision:** version 3 adds `layers` and allows any known encoding; `gating` is present when the model passed a gate. It is written only for a model that is not Tesauro's encoding with one hidden layer; the others keep versions 1 and 2.
**Rationale:** the champion's weights hash, manifest bytes and every checkpoint stay what they were, and the loader refuses a version-1 or 2 manifest that names another encoding, as before.

### Q006-NAMES-AND-FOLDERS

**Decision:** the five names of the table in ADR-019, `td-` and lower-case words, folders `models/<name>/` beside `champion/`, `td-raw-80` the champion's alias; display names "TD Raw 80", "TD Raw 160", "TD Expert 80", "TD Expert 160", "TD Expert Deep" and, for a bot, "TD Expert 80, 1-ply". The rules live in `backgammon_ai/model_names.py`, outside the `td` package, so the registry can list the models without importing numpy.
**Rationale:** the names say how a model differs: the width, the inputs, the depth. A name may not end like a bot, so that `td-x-1ply` is never ambiguous between a model and a bot.

### Q007-TRAINING-FLAGS

**Decision:** `--encoding tesauro-196-v1|expert-v1`, `--hidden-layers 160` or `128,64`, `--hidden-units N` as an alias of `--hidden-layers N`, both an error. The settings are `hidden_units` (the first layer, as before), `second_units` and `encoding`. A manifest records `hidden_units` as it did, `second_units` for two layers, and the encoding in its own field. A resumed run keeps its encoding and layers, like its seed.
**Rationale:** a one-layer Tesauro run writes the same manifest as before and resumes with the same flags; the new fields exist only for the new shapes.

### Q008-GATE-AND-PROMOTION

**Decision:** `backgammon-gate` is unchanged apart from playing each network on its own encoding; `--opponent champion --champion FOLDER` already takes any model's folder. `backgammon-promote --name` writes `models/<name>/` on a passed, matching, newest report of 10,000 games or more, against PubEval, or against the champion that reigns; it refuses a bad name, the alias `td-raw-80` and a planned name with another shape, and never writes `champion/`.
**Rationale:** a variant need not beat the champion to be a model worth keeping and comparing; it must beat PubEval, as the champion did. The champion's own promotion keeps its stricter rule (the report's opponent must be the one that reigns).

### Q009-ARENA-BOTS

**Decision:** for each installed model, `<name>-0ply`, `<name>-1ply` and `<name>-2ply` (top 8 at 1 ply, top 4 at 2), after the `td-*` bots and before the LLM bots, built through `td_policy(plies, folder=model_folder(name))`. `td-raw-80-*` exist today and play as the ladder's bots. The server's catalogue is unchanged.
**Rationale:** "available whenever the model folder exists": no code per model.

### Q010-SMOKE-RESULTS

**Decision:** 2,000 games, seed 1, the champion's schedule over 2,000 games, one process under `nice -n 10`, a 200-game curve every 1,000 games, then a 200-game gate against PubEval (seed 0) and a 200-game duplicate series against Random.
**Result:** the page has the tables. Every shape learns; the expert inputs learn much faster (`td-expert-80`: -2.37 to +0.06 points a game against PubEval, against -2.35 to -1.54 for the raw 80); the training speed is 100.7, 81.1, 43.0, 36.8 and 33.2 games a second for `td-raw-80` (the reference), `td-raw-160`, `td-expert-80`, `td-expert-160` and `td-expert-deep`, with games of 45 to 63 moves.

### Q011-SHARED-FILES

`backend/ai/src/backgammon_ai/` (`model_names.py`, `td/expert.py`, `td/encodings.py` new; `td/network.py`, `td/model.py`, `td/encoding.py`, `td/evaluator.py`, `td/bots.py`, `td/champion.py`, `td/__init__.py`, `arena/registry.py` changed), `backend/training/src/backgammon_training/` (`weights.py`, `learner.py`, `settings.py`, `selfplay.py`, `evaluation.py`, `campaign.py`, `cli.py`, `gating.py`, `promotion.py`, `gating_cli.py`, `errors.py`, `__init__.py` changed), their tests, `.knowledge/` (ADR-019, the variants page, the AI chapter's pages and index, the epic's tickets), the two READMEs.

## Results

- **Speed of the encoding** (1,382 positions of greedy games, batch of 24): raw 1,269,000 positions a second, expert 98,000.
- **Agreement with the engine:** escapes 0 differences in 12,000 side-views; exposure 99.90% (greedy games) and 99.32% (random games), never below the engine's.
- **Smoke trainings** (2,000 games, seed 1): see the variants page, "Smoke trainings".
