# Spec: TD network: Tesauro encoding, forward pass, model files and `TDEvaluator`

**File:** `.knowledge/artifacts/tickets/BG-53/spec.md`
**Task ID:** BG-53
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Give `backgammon_ai` everything it needs to use a TD-Gammon network, and nothing it needs to train one (FR-302, DATA-10), in a new subpackage, `backgammon_ai.td`:
  - **the encoding**: a position becomes Tesauro's 196 inputs, always from the side on roll, and a batch of positions one matrix (Q002);
  - **the network**: a 196-80-5 network of sigmoid units, with a forward pass vectorised over a batch, in float64 arithmetic (Q003);
  - **the outputs**: five probabilities, clamped into a consistent set, and the cubeless equity they give (Q004);
  - **the model files**: `weights.npz` and a versioned `manifest.json`, written deterministically and loaded strictly (Q005);
  - **`TDEvaluator`**, which implements BG-47's `Evaluator`, so the search plays on the network unchanged, and exposes the probabilities for BG-58 and BG-64 (Q006);
  - **ADR-013**, which records the choices the learner (BG-54) and the server (M5) depend on, and numpy as `backgammon-ai`'s first runtime dependency (Q007).
- **Problem.** M4's chain (training, gating, the TD bots, the cube strategy, position analysis) needs one definition of the network's inputs, outputs, files and value scale before any of it can start. A sign error or a silent change in any of them would sink a training campaign or ship a champion that plays a different game than it learned.
- **Goals.** A network that the search accepts unchanged; files that cannot be misread; an encoding and an equity a reader can check by hand; no numpy at import time for the bots that do not use it.

## Success Criteria

- **S001-ADR**: ADR-013 records numpy only, the encoding and its order, the five outputs and the equity, the file format and its versions, the learner's starting recipe and the gradient test as its proof (AC 1).
- **S002-ENCODER**: a position becomes 196 floats in the documented order, and a batch one matrix; hand-computed cases (the start, a bar checker, a point of 7, a bear-off) and every unit boundary pin it; properties check the ranges, the checker count, the perspective flip and the colour mirror (AC 2).
- **S003-FORWARD**: the forward pass computes 80 sigmoid hidden units and five sigmoid outputs for a batch, and matches an independent pure-Python reference within 1e-12 on random weights (the ticket asks for 1e-6) (AC 3).
- **S004-EQUITY-AND-CLAMP**: the equity is BG-47's cubeless equity, from -3 to +3, for the side on roll; the clamp makes a win at least a gammon and a gammon at least a backgammon, on both sides, and is documented where it lives (AC 4).
- **S005-FILES**: `weights.npz` holds the four arrays and `manifest.json` the format and its version, the encoding, the dtype, the shapes, the weights' SHA-256 and the provenance BG-54 fills; loading refuses an unknown version, a wrong shape and a wrong hash, each with its own error (AC 5).
- **S006-EVALUATOR**: `TDEvaluator` implements `Evaluator`, loads its model once, pickles, keeps no state, values a position the same in any batch within 1e-12 (BG-48 Q004), and exposes the five probabilities; `FastExpectiminimax` and `SearchPolicy` accept it unchanged (AC 6).
- **S007-NUMPY**: numpy is `backgammon-ai`'s only new runtime dependency, released at least 14 days before the ticket; the engine keeps none; import-linter and deptry agree; importing the package root, the search, the evaluators or the arena does not import numpy (AC 7).
- **S008-SEEDED-MODEL**: a seeded model, written by a test helper, stands in for the champion in every test (AC 8).
- **S009-QUALITY**: `make check` and `make docs` pass; the AI package stays at 100% line and branch coverage; `make bench-search` prints the evaluators' speed on batches of 300; the AI chapter gets a page on the network; the README and `architecture.md` follow (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-ENCODE**: `encode(position) -> ndarray` of shape `(196,)` and `encode_batch(positions) -> ndarray` of shape `(n, 196)`, float64, for any counts from 0 to 255 (Q002, C002).
- **F002-NETWORK**: `TDNetwork(hidden_weights, hidden_biases, output_weights, output_biases)`, a frozen value of read-only float64 arrays of shapes `(196, H)`, `(H,)`, `(H, 5)`, `(5,)`, with `hidden_layer(inputs)`, `output_layer(hidden)` and `forward(inputs)` (raw outputs), and `random_network(seed, *, hidden_units=80, scale=0.1)` (Q003, C003).
- **F003-OUTPUTS**: `Probabilities(win, win_gammon, win_backgammon, lose_gammon, lose_backgammon)`, checked, with `lose`, `equity` and `flipped()`; `clamp_outputs(raw)` and `equities(outputs)` on arrays of shape `(n, 5)` (Q004, C004).
- **F004-FILES**: `Provenance(run_id, games, seed, hyperparameters)`, `Model(network, provenance, dtype="float32")`, `save_model(model, folder) -> str` (the weights' SHA-256) and `load_model(folder) -> Model` (Q005, C005).
- **F005-EVALUATOR**: `TDEvaluator(network)` and `TDEvaluator.from_folder(folder)`; `evaluate(positions) -> list[float]` and `probabilities(positions) -> list[Probabilities]` (Q006, C006).
- **F006-ERRORS**: `NetworkError` under `AiError`; `InvalidNetworkError` (also a `ValueError`) for values that break the package's rules; `ModelFileError` and its four kinds, `ModelFormatError`, `ModelVersionError`, `ModelShapeError` and `ModelChecksumError` (Q005, C001).
- **F007-BENCHMARK**: `make bench-search` adds an evaluator table: the heuristic and the network on batches of 300 of the workload's positions, and the network one position at a time (Q008, C007).
- **F008-DOCS**: ADR-013; `.knowledge/03-ai/09-td-network.md`; the chapter index; the bot ladder, the search page, `architecture.md` and `backend/ai/README.md` follow.

**Non-Functional Requirements**

- **N001-PERSPECTIVE**: inputs and outputs are always the side on roll's; the same network plays both colours.
- **N002-BATCH-INVARIANCE**: a position's value in any batch is within 1e-12 of its value alone. Measured on 21,600 positions of seeded games against the batches of 300 they came in: the worst difference 1.1e-16, and 66% bit for bit (BLAS sums a lone row in another order).
- **N003-SPEED**: on this machine (Apple M4 Max, numpy on Accelerate), the evaluator values about 1.1 million positions a second in batches of 300 (0.9 µs a position), 25 times as many as one at a time (22 µs), and 7 times as many as the heuristic evaluator (6.2 µs); recorded in Q008.
- **N004-CHEAP-IMPORTS**: numpy is imported by `backgammon_ai.td` only, so the package root, the search, the evaluators and the arena never import it (PY614).
- **N005-SAFE-FILES**: loading never unpickles (`allow_pickle=False`) and checks the weights' hash before reading them.
- **N006-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings (PY400, PY401); 100% coverage of the AI package; tests of a few seconds at most (Z305).

**Dependencies**

- **D001-BG-47**: `Evaluator`, `Position`, the cubeless-equity scale (BG-47 Q001), `Expectiminimax` as the reference.
- **D002-BG-48**: `FastExpectiminimax`, `SearchPolicy`, the 1e-12 tolerance (BG-48 Q004), the search benchmark.
- **D003-ADR-012**: evaluators are picklable and stateless; `PolicyPool` runs them in spawned workers.
- **D004-DOWNSTREAM**: BG-54 trains in this format and encoding; BG-55 commits a champion of about 65 KB; BG-56 registers the TD bots; BG-58 reads the probabilities; BG-64 reads them for replays.

**Edge Cases**

- **E001-EMPTY-BATCH**: no positions give a `(0, 196)` matrix and no values.
- **E002-BIG-POINTS**: a point of 15 gives a fourth unit of 6; a bar of 15 gives 7.5; the encoding refuses counts outside 0 to 255 with `InvalidNetworkError`.
- **E003-VARIANTS**: positions of variants with fewer checkers encode by the same rule (the off unit stays checkers over 15); a network trained on standard games values only standard positions well.
- **E004-SATURATED-UNITS**: the logistic never overflows, however large its input.
- **E005-INCONSISTENT-OUTPUTS**: raw outputs where a gammon exceeds a win, or a loss's gammon exceeds the loss, are clamped; consistent ones are unchanged.
- **E006-TAMPERED-FILES**: a changed byte of the weights, a manifest of another version, encoding or dtype, a missing field or an extra one, an archive with other arrays, other shapes or another dtype, a missing file: each refused with its own error and message.

**Out of Scope**

- Training, the backward pass, self-play and gating (BG-54, BG-55); the TD bots in the arena (BG-56); the cube strategy (BG-58); the server's analysis port (BG-64).
- Position-dependent output rules (no gammon once the loser has borne off, as GNU Backgammon applies); a later evaluator may add them.
- A faster encoding or move generator: the benchmark shows the network is not the cost of a search (Q008).

## Technical Approach

- **Measure first (PY601).** Prototypes in the session's scratch folder timed three encoders (a nested-tuple conversion 346 µs a batch of 300; counts as bytes with a lookup table 144 µs; counts as bytes with comparisons 107 µs), the forward pass (109 µs a batch of 300), the batch invariance of BLAS (N002) and a deterministic archive writer (65,638 bytes for float32 weights; `np.savez` stamps the time into the archive).
- **Test first (Y415):** the encoder against hand-computed vectors and properties; the forward pass against a pure-Python reference; the files' round trip and each refusal; the evaluator against the search's reference; the imports in a fresh interpreter.
- **The reference stays the oracle:** `Expectiminimax` checks the fast search on the network, as on the heuristic.

### Related ADRs

- `ADR-013`: numpy TD training (written with this ticket): the encoding, the outputs, the equity, the files, the learner's recipe.
- `ADR-012`: evaluators are picklable and stateless; workers are spawned.
- `ADR-002`: the engine stays pure; the AI package stays off the server's stack.

### Code Quality Considerations

- PY611 (vectorised numpy for the batch), PY614 (numpy imported only where the network is used), PY108 (`Final` constants for every number of the encoding, Z400), PY301 (frozen, slotted values: the network, the probabilities, the provenance, the model), PY302 (pure functions: the encoder, the clamp, the equity), PY500 and PY507 (one error per refusal), PY100 and PY109 (typed arrays, no `Any`), PY405 and Y413 (doctests), Y103 (the evaluator receives its network), Y414 (properties), Z304 (edge cases listed above).

## Detailed Component Design

- **C001-ERRORS** (`td/errors.py`): `NetworkError(AiError)`; `InvalidNetworkError(NetworkError, ValueError)`; `ModelFileError(NetworkError)` with `ModelFormatError`, `ModelVersionError`, `ModelShapeError`, `ModelChecksumError`.
- **C002-ENCODING** (`td/encoding.py`): `ENCODING_ID = "tesauro-196-v1"`, `INPUTS = 196`, `SIDE_INPUTS = 98`, `UNITS_PER_POINT = 4`, `BAR_INPUT = 96`, `OFF_INPUT = 97`, `BAR_SCALE = 2`, `OFF_SCALE = 15`, `MAX_COUNT = 255`; `encode`, `encode_batch`.
  - **L001-BATCH**: join each position's 52 counts as bytes (a count outside 0 to 255 is refused); read them as a `(n, 2, 26)` array of `uint8`; fill a `(n, 2, 98)` float64 array: for the 24 points, the three comparisons and the halved excess; then the bar halved and the borne-off checkers over 15; reshape to `(n, 196)`.
- **C003-NETWORK** (`td/network.py`): `HIDDEN_UNITS = 80`, `INITIAL_SCALE = 0.1`; `TDNetwork` (frozen, slotted, `eq=False`; `__post_init__` checks the shapes and finiteness and keeps read-only float64 copies; `__reduce__` rebuilds through the constructor, so an unpickled copy is read-only too); `hidden_units`; `hidden_layer`, `output_layer`, `forward`; `random_network`.
  - **L002-FORWARD**: `hidden = σ(inputs @ hidden_weights + hidden_biases)`, `outputs = σ(hidden @ output_weights + output_biases)`, with `σ(z) = 0.5 + 0.5 tanh(z / 2)`.
- **C004-OUTPUTS** (`td/outputs.py`): `OUTPUTS = 5`, `OUTPUT_NAMES`; `Probabilities`; `clamp_outputs`; `equities`.
  - **L003-CLAMP**: `win_gammon = min(win_gammon, win)`, `win_backgammon = min(win_backgammon, win_gammon)`, `lose_gammon = min(lose_gammon, 1 - win)`, `lose_backgammon = min(lose_backgammon, lose_gammon)`.
  - **L004-EQUITY**: `2 win - 1 + win_gammon + win_backgammon - lose_gammon - lose_backgammon`, left to right, in the array function and the property alike, so they agree to the last bit.
- **C005-MODEL-FILES** (`td/model.py`): `FORMAT = "backgammon-td-network"`, `FORMAT_VERSION = 1`, `WEIGHTS_FILE`, `MANIFEST_FILE`, `ARRAY_NAMES`, `Dtype`, `Hyperparameter`; `Provenance`, `Model`, `save_model`, `load_model`.
  - **L005-SAVE**: the arrays in the model's dtype; each written as a `.npy` member of an uncompressed ZIP archive with a fixed date, mode and system, so the same weights always give the same bytes; the archive's SHA-256; the manifest as JSON with two-space indents and a fixed key order.
  - **L006-LOAD**: read and parse the manifest; check the format, then the version, then the fields, the encoding, the dtype, the shapes (consistent with 196 inputs, one hidden size and 5 outputs) and the provenance; read the weights' bytes and check their hash; open the archive, check its members, then each array's dtype and shape; build the network.
- **C006-EVALUATOR** (`td/evaluator.py`): `TDEvaluator` (slots: `network`); `from_folder`; `evaluate` and `probabilities`, both through one private step that encodes, runs the network and clamps.
- **C007-BENCHMARK** (`backend/ai/benchmarks/search_benchmark.py`): the unfinished positions the workload's plays lead to, in batches of 300, valued by `HeuristicEvaluator` and by `TDEvaluator(random_network(53))`, and by the network one position at a time.
- **C008-CONTRACTS** (root `pyproject.toml`): a protected contract, only `backgammon_ai.td` imports numpy; `backgammon_ai.td` joins the light contracts (no pool, asyncio or multiprocessing); the search may not import it.

## Testing Strategy

- **U001-ENCODER-CASES**: the starting position, a bar checker, a point of 7, a bear-off position, the opponent's half, each against a vector written out by hand; the counts 0 to 5 and 15 on a point, unit by unit.
- **U002-ENCODER-PROPERTIES**: on drawn boards of any variant: 196 finite floats; the three first units of a point are 0 or 1 and never rise; the fourth is positive only above three checkers; the bar and the tray are scaled counts; the checkers add up to the side's total; the counts decode back; the inputs with the other side on roll are the two halves swapped; the colour mirror (`flip`) changes nothing; a batch is its rows; an empty batch; counts outside 0 to 255 are refused.
- **U003-FORWARD**: against a pure-Python reference (its own encoder and `math.exp`) on drawn positions and random networks of 1 to 8 hidden units, and on the seeded 80-unit network, within 1e-12; outputs in [0, 1]; a batch row equals the row alone within 1e-12; huge inputs saturate without a warning.
- **U004-NETWORK-VALUES**: the shapes and the finiteness checked; the arrays read-only and copied; a pickled copy read-only and equal; `random_network` reproducible, its range and its hidden size; settings refused.
- **U005-OUTPUTS**: the clamp on each violated constraint and on consistent outputs; a property that clamped outputs are consistent; the equity of each certain result (+1, +2, +3, -1, -2, -3), of an even game, and its bounds; `Probabilities` checks, `lose`, `equity`, `flipped()` (twice is the identity up to rounding; the equity changes sign).
- **U006-FILES**: the round trip in float32 (the weights rounded once) and in float64 (exact); the files' contents; the same model saved twice gives the same bytes; the seeded model's size; every refusal of E006, each with its error.
- **U007-EVALUATOR**: the contract (an `Evaluator`, values in −3..+3, an empty batch); values equal to the probabilities' equities to the last bit; batch invariance within 1e-12 as a property, and against shuffled batches; `from_folder`; pickling.
- **I001-SEARCH**: on seeded decisions, `FastExpectiminimax` on the network gives the reference's values within 1e-12 at 1 ply, and the same play wherever the best play leads by more than the tolerance; `SearchPolicy(TDEvaluator(model), plies=1)` plays a whole game against the Random bot, every play legal; a spawned worker decides as the policy does in-process.
- **I002-IMPORTS**: in a fresh interpreter, importing the package root, the search, the evaluators and the arena leaves numpy unimported; importing `backgammon_ai.td` imports it.
- **I003-BENCHMARK**: the one-game run of the search benchmark prints the evaluator table.
- **M001-MANUAL**: the starting position's inputs, printed and read against Tesauro's description (the page on the network shows them).

## Risk Assessment

- **R001-SIGN-ERRORS**: a perspective mistake would make the network value the wrong side. Mitigation: one perspective everywhere (the side on roll), the flip properties on the encoder, `Probabilities.flipped()` tested, and the search's reference check on the network.
- **R002-SILENT-FORMAT-DRIFT**: a model read with the wrong encoding or shapes plays nonsense without failing. Mitigation: the encoding id, the format version, the shapes and the hash are all checked; unknown fields are refused.
- **R003-BATCH-DEPENDENCE**: BLAS sums a row in another order depending on the batch. Mitigation: float64 arithmetic keeps the difference near 1e-16, far inside the search's 1e-12; a property checks it.
- **R004-IMPORT-COST**: importing the network, numpy included, takes about 70 ms. Mitigation: only `backgammon_ai.td` imports it, enforced by import-linter and checked in a fresh interpreter.

## Open Questions

Every question is decided; the decisions are recorded for BG-54 to BG-64.

### Q001-PACKAGE-LAYOUT
**Decision:** a subpackage, `backgammon_ai.td`, with one module per concern: `encoding`, `network`, `outputs`, `model` (the files), `evaluator` and `errors`; its `__init__` re-exports every public name. Neither the package root nor `backgammon_ai.evaluators` imports it, so `TDEvaluator` is imported from `backgammon_ai.td`.
**Rationale:** `backgammon_ai.evaluators` is imported by the arena's registry, which every bot's run loads: putting the network there would import numpy for the random bot. A protected import contract keeps numpy inside `backgammon_ai.td`; the search's contract forbids it to import the network, as it does every concrete evaluator.

### Q002-ENCODING
**Decision:** `tesauro-196-v1`: for the side on roll, then its opponent, 98 inputs each, in that side's own numbering: for points 1 to 24, four units (on for at least 1, 2 and 3 checkers; the fourth holds the checkers above three, halved); then the bar's checkers, halved; then the borne-off checkers, over 15. Input `98 s + 4 (p - 1) + u` is unit `u` of point `p` of side `s` (0 on roll, 1 the opponent); `98 s + 96` the bar, `98 s + 97` the tray. Counts may be 0 to 255 (the search's limit); the encoder refuses others.
**Rationale:** Tesauro's encoding (198 inputs) with the two turn units dropped: the perspective is always the side on roll, so they would be constant. Each side in its own numbering makes the perspective flip the swap of two halves, and keeps the encoder one function applied twice. The batch reads the counts as bytes, which a prototype found 3.2 times faster than converting the tuples (Technical Approach).

### Q003-NETWORK-AND-ARITHMETIC
**Decision:** 196 inputs, H hidden sigmoid units, 5 sigmoid outputs; H = 80 for new networks, and read from a model's shapes, so a campaign may try another size without a format change. Arrays are oriented inputs by outputs (`inputs @ hidden_weights`). The weights may be stored in float32 or float64 (Q005); the arithmetic is float64. The logistic is computed as `0.5 + 0.5 tanh(z / 2)`, which equals `1 / (1 + exp(-z))` and never overflows. The forward pass returns the raw outputs; `hidden_layer` and `output_layer` are public, for the learner's backward pass. `random_network` draws every parameter uniformly in [−0.1, 0.1] from numpy's `default_rng(seed)`: the learner's starting point, the tests' seeded model and the benchmark's network.
**Rationale:** float64 arithmetic keeps a value's dependence on its batch near 1e-16 (N002), where float32 would move it by about 1e-7, beyond BG-48's 1e-12; the network is small enough that float64 costs nothing measurable (0.11 ms a batch of 300). The network keeps read-only copies, so a value cannot change behind an evaluator's back (ADR-012).

### Q004-OUTPUTS-CLAMP-EQUITY
**Decision:** the outputs, in order, are the side on roll's chances of a win, of a gammon or better, of a backgammon, of losing a gammon or worse and of losing a backgammon. The clamp (L003) lives between the network and its readers: `forward` returns raw sigmoid outputs, which the learner differentiates, and `TDEvaluator` clamps before anyone reads a probability or an equity. The equity is `2 win - 1 + win_gammon + win_backgammon - lose_gammon - lose_backgammon` (L004): the points per game the side on roll expects in a money game without the cube, BG-47's scale. `Probabilities` checks its values (in [0, 1], a win at least a gammon, a gammon at least a backgammon, on both sides) and gives `flipped()`, the same chances for the other side, which BG-64 needs for White's view and BG-58 for the doubled side.
**Rationale:** cumulative outputs (GNU Backgammon's convention) let one clamp express "a gammon is a kind of win"; the equity counts a backgammon win as 1 + 1 + 1 = 3 and a single win as 1. The clamp cannot live in the forward pass without hiding from the learner what the network computed. `flipped()` takes `1 - win` once, so applying it twice restores the chances up to one rounding; it re-clamps the loss side by at most one rounding so that the result passes its own checks.

### Q005-MODEL-FILES
**Decision:** format `backgammon-td-network`, version 1:
- `weights.npz`: an uncompressed ZIP archive of four `.npy` members, `hidden_weights`, `hidden_biases`, `output_weights`, `output_biases`, written with a fixed date, mode and system, so the same weights always give the same bytes and the same SHA-256 (`np.savez` stamps the time);
- `manifest.json`, with exactly these fields: `format`, `format_version`, `encoding`, `dtype` (`float32` or `float64`), `shapes` (the four arrays'), `weights_sha256`, and `provenance` (`run_id`, `games`, `seed`, `hyperparameters`, which BG-54 fills);
- loading checks, in order: the files exist and the manifest is a JSON object (`ModelFormatError`); the format; the version (`ModelVersionError`); the fields, the encoding, the dtype (`ModelFormatError`); the shapes against 196 inputs, one hidden size and 5 outputs (`ModelShapeError`); the provenance (`ModelFormatError`); the weights' hash (`ModelChecksumError`); the archive's members, dtype and shapes (`ModelFormatError`, `ModelShapeError`). It never unpickles.
**Rationale:** float32 is the champion's dtype: 65,638 bytes, the blueprint's "about 65 KB", far below the 500 KB limit of the large-file hook; float64 lets BG-54 checkpoint exactly, so that a resumed run equals an uninterrupted one. Deterministic bytes tie a gating report to the weights, not to the moment they were written (BG-55 promotes on the hash). A strict loader refuses what it does not understand: a later field, such as BG-55's gating summary, comes with format version 2, which the loader then accepts beside 1.

### Q006-EVALUATOR
**Decision:** `TDEvaluator(network)` holds only its network; `TDEvaluator.from_folder(folder)` loads a model once. `evaluate` returns Python floats; `probabilities` returns `Probabilities`, whose `equity` is the value `evaluate` gives, to the last bit. A pickled evaluator carries its float64 arrays (about 130 KB), so a worker needs no file.
**Rationale:** the network is the evaluator's whole configuration, as ADR-012 asks; pickling the arrays keeps a worker's copy independent of the file system. Measured: a `SearchPolicy` on the network pickles into 129,823 bytes and makes a round trip in about 30 µs in-process, against milliseconds for a decision; BG-56 decides whether workers should rather keep the network from their start-up.

### Q007-NUMPY
**Decision:** `numpy==2.5.5`, released on 2026-11-15 (40 days before the ticket), the newest release; a runtime dependency of `backgammon-ai` only. The lock gains numpy and nothing else. The server image gains it through `backgammon-ai`, as M5's TD seats and analysis need; the training package (BG-54) declares its own.
**Rationale:** the ticket's AC 7; the exact pin follows the ticket's instruction, for Dependabot to move.

### Q008-BENCHMARK
**Decision:** `make bench-search` gains an evaluator table, printed after the search table: the unfinished positions the workload's plays lead to, in batches of 300, valued by the heuristic and by the network (seed 53, untrained: the arithmetic is the same for any weights), and by the network one position at a time. Recorded on 2026-12-25 with `make bench-search ARGS="--games 60 --every 0"` (load average 4.8; the search rows matched BG-48's):

```text
evaluator  batch  positions  positions/s  us/position
heuristic    300     40,314      160,945          6.2
td             1     40,314       45,171         22.1
td           300     40,314    1,124,826          0.9
```

**Rationale:** the ticket asks for evaluations per second on batches of 300; the search benchmark already holds a seeded workload of real positions. A batch of 300 is 25 times as fast a position as a batch of 1, where numpy's fixed cost per call dominates, and 7 times as fast as the heuristic. A 1-ply decision values about 2,250 positions: some 2 ms of the network, against 14 ms of the heuristic's 17 ms decision, so the move generator, not the network, will be the cost of a TD search (BG-56 measures it).

### Q009-SHARED-FILES
**Decision:** small edits, listed in the hand-off: the root `pyproject.toml` (import contracts), `backend/ai/pyproject.toml` and `uv.lock` (numpy), `test_package.py` (the runtime dependencies), `evaluators/__init__.py` (where the network lives), `search_benchmark.py` and its test, the AI README, the chapter index, the bot ladder, the search page, `architecture.md`.
