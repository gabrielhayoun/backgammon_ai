# ADR-013: numpy TD training

**Status**: Accepted

**Date**: 2026-12-25

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (package boundaries: the engine stays pure, and training stays out of the server), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (evaluators and policies are picklable and stateless, and run in spawned workers)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-53/spec.md`, `.knowledge/artifacts/tickets/BG-53/plan.md`, `.knowledge/artifacts/tickets/BG-47/spec.md` (the evaluator contract and its scale), `.knowledge/artifacts/tickets/BG-48/spec.md` (batches and the 1e-12 tolerance), `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Component 7, Decision 13, Risks 2 and 3)

## Context

Milestone M4 teaches the built-in AI by self-play: a TD-Gammon network, 196 inputs, 80 hidden units and 5 outputs, about 16,000 parameters, trained with TD(λ) and played by the bots of the ladder. Several pieces of the platform depend on the same definition of that network:

- the learner (BG-54) trains it, offline, for hours;
- the gate and the promotion (BG-55) compare models and commit a champion, about 65 KB, to the repository;
- the TD bots (BG-56) search on it, through BG-47's `Evaluator` contract, in the arena and in the server's process pool;
- the cube strategy (BG-58) and the replays' analysis (BG-64) read its probabilities.

They must agree on what a position looks like to the network, what its outputs mean, how its value is read on the search's scale, and how a model travels from the learner to the server. A sign error or a silent change in any of them would sink a training campaign, or ship a champion that plays a different game from the one it learned. The network is tiny by today's standards, but it must train fast enough on a laptop (Risk 2), and TD-Gammon reproductions often fail to learn for reasons that are hard to see (Risk 3).

## Decision

1. **numpy only, no deep-learning framework.** The forward pass, and the learner's backward pass, are written by hand in numpy.
   - Inference lives in `backgammon_ai.td`: the encoding, the network, its outputs, its files and `TDEvaluator`. numpy is `backgammon-ai`'s runtime dependency, and only `backgammon_ai.td` imports it, so the bots that do not use the network never pay for its import (an import contract enforces it).
   - Learning lives in `backgammon_training` (BG-54), a package of its own that the server image never contains.
2. **The network.** 196 inputs, a hidden layer of sigmoid units (80 for new networks; a model's file gives its size), and 5 sigmoid outputs:
   - `hidden = σ(inputs · W₁ + b₁)` and `outputs = σ(hidden · W₂ + b₂)`, with W₁ of shape (196, H), b₁ (H), W₂ (H, 5) and b₂ (5);
   - σ is the logistic function, computed as `0.5 + 0.5 tanh(z / 2)`, which never overflows;
   - the arithmetic is float64, whatever the stored precision, so a position's value moves with its batch only by rounding, near 1e-16, far inside the 1e-12 that BG-48's search allows.
3. **The encoding**, `tesauro-196-v1`: Tesauro's encoding, always from the side on roll. The side on roll, then its opponent, each in its own numbering, have 98 inputs each:

   | Inputs of a side | Meaning | Value |
   |---|---|---|
   | `4 (p - 1)` to `4 (p - 1) + 3`, for points p = 1 to 24 | the checkers n on point p | 1 if n ≥ 1; 1 if n ≥ 2; 1 if n ≥ 3; (n − 3) / 2 if n > 3 |
   | 96 | the checkers on the bar | n / 2 |
   | 97 | the checkers borne off | n / 15 |

   The side on roll's inputs are 0 to 97, its opponent's 98 to 195. Tesauro's two units for the side to move are dropped: the perspective is always the side on roll, so one network plays both colours, and the inputs with the other side on roll are the same two halves, swapped.
4. **The outputs and the equity.** The outputs are the side on roll's chances, cubeless: of a win, of a gammon or better, of a backgammon, of losing a gammon or worse, and of losing a backgammon.
   - **The clamp.** The network's raw outputs need not be consistent, so before anyone reads them they are clamped: a gammon is at most a win, a backgammon at most a gammon, and likewise for the loss, whose chance is 1 minus the win. The forward pass itself returns the raw outputs, which the learner differentiates.
   - **The equity** is BG-47's cubeless equity, the points per game the side on roll expects in a money game without the cube, from −3 to +3: `2 win − 1 + win gammon + win backgammon − lose gammon − lose backgammon`.
   - **The flip.** The same chances for the other side are the win and the loss swapped, a gammon won for a gammon lost: the learner's target for the mover's previous position is the flipped value of the next one (BG-54).
5. **The files.** A model is a folder of two files, format `backgammon-td-network`, version 1:
   - `weights.npz`: an uncompressed ZIP archive of four `.npy` arrays, `hidden_weights`, `hidden_biases`, `output_weights` and `output_biases`, written so that the same weights always give the same bytes (a fixed date, mode and system on every member);
   - `manifest.json`: exactly the format and its version, the encoding, the dtype (`float32` for a champion, about 65 KB; `float64` for a learner's exact checkpoints), the four shapes, the SHA-256 of `weights.npz`, and the provenance (the run's id, the games played, the seed and the hyperparameters);
   - **loading is strict**: it refuses an unknown format version, shapes that do not make a 196-H-5 network, and weights whose hash differs from the manifest's, each with its own error, and anything else outside the format (a missing file, an unknown encoding or dtype, a missing or an extra field) with a fourth; it never unpickles. A network with other inputs gets a new encoding id and a new format version; a new field, such as the gate's summary (BG-55), gets a new format version, which the loader then reads beside the old one. Nothing changes silently.
6. **The learner's starting recipe** (BG-54): greedy self-play at 0 plies, each side playing the play whose resulting position its own network values best; TD(λ) with eligibility traces and λ = 0.7, updating after every move; a learning rate decaying from 0.1 to 0.01 over the planned games; initial weights drawn uniformly in [−0.1, 0.1] from a seeded generator; terminal targets the actual result as a five-vector (a single game, a gammon or a backgammon, for the winner and the loser). These are a starting point, kept as settings: BG-55's campaign may tune them, and records what it used in the provenance.
7. **The proof of the learner** is a finite-difference test: the analytic gradient of every parameter agrees with central differences on float64 copies, for random weights and inputs, within a documented tolerance (BG-54). The learner is not optimised before that test and the perspective flip are green.

## Rationale

- **The network is too small for a framework.** At about 16,000 parameters, a batch of 300 positions costs about 0.1 ms in numpy. PyTorch or JAX would add hundreds of megabytes to the developer's environment and to the server image, which loads the champion, for no measurable gain; numpy's Linux wheel is about 16 MB, it was already the platform's planned dependency (AGENTS.md), and one subpackage imports it.
- **Transparency.** A hand-written forward and backward pass, checked by a finite-difference test, is short and visible; a framework's automatic differentiation hides exactly the part of a TD-Gammon reproduction that usually goes wrong: the targets and the perspective, not the gradient arithmetic.
- **One perspective, one flip.** Valuing every position for its side on roll is the search's contract already (BG-47), so the network plugs into it unchanged, and the sign errors that sink reproductions are confined to one small, tested function.
- **Tesauro's encoding** is the documented baseline, light to compute, and the one TD-Gammon's first version learned from alone, without hand-made features. Richer encodings (GNU Backgammon's 250 inputs) make stronger networks but need more code and more training; they remain possible under a new encoding id.
- **Five cumulative outputs** give the gammon and backgammon chances that the cube strategy and the analysis need, and an equity on the search's scale; one output (the chance of winning) could not tell a gammon from a single game.
- **float64 arithmetic** keeps the batch invariance the fast search relies on; float32 would move values by about 1e-7. **float32 storage** halves the champion (65 KB instead of 130 KB), and float32 to float64 and back is exact, so a champion saved again is byte for byte the same.
- **Boring, deterministic files.** `.npz` and JSON are readable by any numpy and any editor, with no code execution on load (unlike a pickle); deterministic bytes make the SHA-256 name the weights, which BG-55's promotion relies on to tie a gating report to its candidate.
- **Alternatives considered:**
  - *PyTorch or JAX* (the blueprint's option A): heavy dependencies for a tiny network.
  - *A pickled model*: loading it would execute code, and its format follows the code's classes.
  - *ONNX or safetensors*: a further dependency, for no reader that needs it.
  - *`np.savez`*: it stamps the time into the archive, so the same weights would have a different hash at every save.
  - *A lenient loader that ignores what it does not know*: a model of another encoding or shape would load and play nonsense without failing.
  - *Clamping inside the forward pass*: the learner would differentiate the clamp instead of the network.

## Consequences

### Positive

- The learner, the bots, the cube strategy and the analysis share one definition of the network, written down here and checked by tests.
- The search accepts the network unchanged, and bots that do not use it never import numpy.
- A model file cannot be misread: every mismatch is refused with a precise error before a value is computed.
- The champion is small enough to commit, and its hash identifies its weights.

### Negative

- The backward pass is written and maintained by hand, and must be proven by its gradient test before any campaign.
- numpy joins the server image (its Linux wheel is about 16 MB), because M5's TD seats and analysis run there.
- Adding a field to the manifest means a new format version and a loader that reads both.
- Tesauro's encoding knows nothing of features a richer encoding would give (pip counts, hit chances, primes); a stronger network would need a new encoding and a new training campaign.

### Neutral

- BLAS may sum a lone row in another order than a batch, so a position's value can differ by rounding between batches; the search's tolerance absorbs it, and two plays within it of each other may swap (BG-48).
- Position-dependent output rules (no gammon once the loser has borne off) are left to a later evaluator.
- A pickled evaluator carries its weights, about 130 KB in float64: whether pool workers should rather keep the network from their start-up is BG-56's measurement.

## Related Guidelines

**Guidelines (Y###, PY###) - what to follow:**

- **PY611-NUMPY-PANDAS**: the encoding, the forward pass, the clamp and the equity are vectorised over a batch.
- **PY614-LAZY-IMPORTS**: numpy is imported by `backgammon_ai.td` only.
- **PY301-FROZEN-DATACLASSES**: the network, its probabilities, the provenance and the model are frozen values; the network's arrays are read-only.
- **PY302-PURE-FUNCTIONS**: the encoder, the clamp and the equity depend only on their arguments.
- **PY507-CUSTOM-EXCEPTIONS**: one error for each kind of refusal of a model's files.
- **Y414-PROPERTY-TESTING**: the encoding's flip and ranges, the forward pass against a pure-Python reference, the batch invariance.

**Anti-patterns (Z###, PZ###) - what to avoid:**

- **Z400-MAGIC-NUMBERS**: every number of the encoding and of the files is a named constant.
- **PY600-PREMATURE-OPTIMIZATION**: the learner is correct, by its gradient test, before it is fast.

## References

- `backend/ai/src/backgammon_ai/td/` and `.knowledge/03-ai/09-td-network.md`
- Gerald Tesauro, "Practical Issues in Temporal Difference Learning", Machine Learning 8, 1992, and "Temporal Difference Learning and TD-Gammon", Communications of the ACM 38(3), 1995
- Richard S. Sutton and Andrew G. Barto, *Reinforcement Learning: An Introduction*, second edition, 2018, section 16.1, which describes TD-Gammon's encoding unit by unit
- GNU Backgammon's evaluator, whose five outputs are cumulative in the same way
- [The `.npy` format, `numpy.lib.format`](https://numpy.org/doc/stable/reference/generated/numpy.lib.format.html)
