# ADR-019: TD model variants: encodings, architectures, naming, and how variants are compared

**Status**: Accepted

**Date**: 2026-12-27

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-013](ADR-013-numpy-td-training.md) (the network, its encoding, its files and the learner: this ADR extends each one and changes none of them), [ADR-011](ADR-011-fibs-rating-for-bots.md) (the ratings that place a variant on the ladder), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (evaluators stay picklable and stateless)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-87/spec.md`, `.knowledge/artifacts/tickets/BG-87/plan.md`, `.knowledge/artifacts/tickets/BG-55/spec.md` (the gate and the champion), `.knowledge/artifacts/tickets/BG-56/spec.md` (the TD bots)

## Context

The committed champion is ADR-013's network: Tesauro's 196 raw inputs, 80 hidden units, five outputs, trained for 300,000 games of self-play. It beats PubEval, and it is TD-Gammon 1.0's recipe, with none of what stronger programs add: hand-crafted inputs, larger and deeper networks. The owner asked to improve the methodology without replacing the champion: add models that differ from it in one stated way each, with names that say how.

Several pieces must stay in step for a variant to be possible, and none may change what the champion computes:

- the **encoding** that turns a position into inputs, and the manifest that names it, since a network reads one encoding only;
- the **network**, which must take other numbers of inputs and a second hidden layer;
- the **learner**, whose hand-written backward pass and traces must cover both shapes, and keep the proof that covered the first;
- the **files**, which must record the encoding and the layers, and still be read by the code that reads the champion;
- the **names and folders** the variants live in, the tools that train, gate and promote them, and the arena bots that play them;
- the **comparison**: what makes the evidence for "this change helps" fair.

## Decision

1. **A second encoding, `expert-v1`**, 229 inputs: the 196 of `tesauro-196-v1`, bit for bit, then 33 hand-crafted ones, 15 for each side (the side on roll's, then its opponent's, each from that side's own point of view) and 3 shared.
   - Per side: pips; blots; blot exposure (the share of the opponent's 36 rolls that hit at least one blot); escapes (the share of the side's own 36 rolls that take its rearmost checker past the opponent's made points in front of it, in the opponent's home and outer boards); the longest prime; home-board points; anchors in the opponent's home board; an advanced anchor (the opponent's 4- or 5-point); checkers back and checkers home; spares; the tallest stack; made points; the rearmost point; crossovers.
   - Shared: contact, the race lead and the pip ratio.
   - Each value is normalised to about 0 to 1 (the race lead to -1 to 1). The definitions are the table of `.knowledge/03-ai/19-td-variants.md` and the code's `SIDE_FEATURES` and `SHARED_FEATURES`.
   - Swapping the sides swaps the two blocks; the shared ones follow (contact stays, the lead changes sign, the ratio becomes its complement).
2. **Exposure and escapes are counted over the 36 rolls exactly as the rules play them, with bit masks.** A position becomes one bit mask for each point, the dice move a whole mask at once (a shift), and the 21 distinct rolls are handled together, so no Python loop runs for a position or a roll. The count follows the engine's `legal_plays` on positions of real games: escapes exactly, shots but for one rule, that a player must use both dice, which can make a hit with one die illegal. The fast count can only over-count there, never under-count; the measured agreement is in the page and the spec, and a test holds it.
3. **One network class for every shape.** `TDNetwork` takes any number of inputs, any number of hidden units and an optional second hidden layer (`second_weights`, `second_biases`), with the same five logistic outputs and float64 arithmetic. A network without a second layer does exactly the arithmetic it always did, to the last bit, and the champion's outputs are tested against the original formula. More than two hidden layers are not supported: nothing here argues for them.
4. **The learner covers both shapes.** The backward pass is extended by hand, with the signal reaching the second layer being the one the first layer had in the network of one, and the first layer's signal its propagation through the second layer's weights. The proof is extended in the same way as it was made: finite differences on every parameter of both shapes (and on the expert inputs), the worked game, and the independent learner that replays a game with plain loops and numeric gradients. The one-layer code path is left as it was, so every existing run resumes and reproduces to the bit.
5. **Manifest format 3** records the encoding and the layers (`layers: [inputs, hidden..., 5]`) and carries the gate's summary when there is one. It is written only for a model that is not Tesauro's encoding with one hidden layer; those keep format 1 (a checkpoint) or 2 (the champion), unchanged. The loader reads all three, refuses what it does not know as before, and checks that the encoding's input count is the network's.
6. **Names and folders.** A named model lives in `backend/ai/src/backgammon_ai/models/<name>/`, beside `champion/`, which stays as it is. The family has five planned names:

   | Name | Encoding | Hidden layers | What differs from the champion |
   |---|---|---|---|
   | `td-raw-80` | `tesauro-196-v1` | 80 | nothing: an alias of the champion, whose folder stays `champion/` |
   | `td-raw-160` | `tesauro-196-v1` | 160 | the width |
   | `td-expert-80` | `expert-v1` | 80 | the inputs |
   | `td-expert-160` | `expert-v1` | 160 | the inputs and the width |
   | `td-expert-deep` | `expert-v1` | 128, then 64 | the inputs and a second layer |

   A name is `td-` and lower-case words and digits joined by hyphens, and does not end like a bot (`-0ply`, `-1ply`, `-2ply`, `-baseline`). A planned name is promoted only as its planned shape.
7. **Tools.**
   - `backgammon-train` takes `--encoding tesauro-196-v1|expert-v1` and `--hidden-layers 160` or `128,64`; `--hidden-units N` stays as an alias of `--hidden-layers N`, so old run folders resume. The network's shape is fixed for a run, like its seed.
   - `backgammon-gate` plays a candidate against PubEval or against any model's folder (`--opponent champion --champion FOLDER`), each network on its own encoding.
   - `backgammon-promote --name <name>` writes `models/<name>/` on a report that passed against PubEval, or against the champion that reigns. It never writes `champion/`, and refuses the champion's own alias. Promotion to the champion is unchanged.
8. **Arena bots.** For every named model whose folder holds a manifest, the registry has `<name>-0ply`, `<name>-1ply` and `<name>-2ply`, shown as "TD Expert 80, 1-ply". The names are read from the folders without importing numpy. The existing bots and the server's catalogue do not change; adding a variant to the catalogue waits for results (BG-88).
9. **How variants are compared.** A variant differs from the champion in one stated way (the width, the inputs, or both and depth), and is trained with the champion's recipe unchanged: λ = 0.7, a rate from 0.1 to 0.01 over the same 300,000 games, the same initial scale, seed 1. Then, on the same dice: a learning curve against PubEval, a 10,000-game duplicate gate against PubEval and one against the champion, the speed at 0 and 1 ply, and a round-robin with FIBS ratings. A variant is promoted on its PubEval gate, as the champion was; whether it also beats the champion is the result, not a condition. BG-88 runs it.

## Rationale

- **The champion must not move.** Its weights, its manifest and its bots are tested, shipped and rated. Variants are new models that sit beside it, so a bad variant costs nothing, and a good one is added, not substituted.
- **Hand-crafted inputs are the best-documented improvement.** TD-Gammon 2.0 added them to the raw inputs and became much stronger. They give the network what it would otherwise need many games to discover: how far each side has to go, how exposed its blots are, whether its back checkers can escape. A first smoke training of 2,000 games shows the effect (the page has the numbers).
- **A single number for exposure and escapes is only useful if it is right.** So it is counted by the rules (dice, blocked points, the bar), not estimated, and tested against the engine.
- **Speed decides what is trainable.** The inputs are computed for every candidate position, thousands for each game. A mask per position and shifts for the dice cost about 9 microseconds a position, against 0.7 for the raw encoding, and a training of 300,000 games stays a matter of hours.
- **One class, one proof.** A sibling class for the deep network would split the loader, the evaluator and the learner in two. One class with an optional layer keeps one path, and the proof tests cover the new shape the way they covered the old.
- **A new manifest version, only when needed.** Old files keep their version and their bytes, so the champion's SHA-256 and every run folder are untouched; a reader of format 1 or 2 never sees a model it cannot read.
- **Names say how a model differs**, and the alias keeps the champion in the family without moving it.
- **Alternatives considered:**
  - *Replace the champion's encoding or width in place*: it would orphan its weights, its gate and its ratings, and make every comparison against a moving target.
  - *A sibling `DeepNetwork` class*: two code paths for the evaluator, the loader and the learner.
  - *More hidden layers, or other activations*: nothing supports the work yet; two layers answer the question of depth.
  - *Estimating exposure from distances alone (shot counts without blocked points)*: cheap, but it says a roll hits when a made point stops it.
  - *Calling the engine's `legal_plays` for every position*: exact, and about 1.8 milliseconds a position against about 10 microseconds, too slow for a training of hundreds of thousands of games.
  - *Varying several things per variant without a controlled baseline*: the result could not say which change helped.

## Consequences

### Positive

- The owner can train and compare networks that differ in one stated way, with the machinery and its proofs in place.
- The champion, its bots and the server are unchanged to the bit; old run folders resume.
- Any model plays in the arena and the search with no code of its own.

### Negative

- The expert encoding makes training slower: about 9 microseconds a position, and larger networks cost more (the page has the games per second of each shape).
- The fast shot count over-counts on the rare positions where the rule that both dice must be played forbids a one-die hit.
- Two encodings and three manifest versions are more to maintain; a new field means a new version, as before.
- The arena's registry grows by three bots for each model that exists.

### Neutral

- `backgammon_ai.model_names` reads the models' folders, so adding a model is adding a folder.
- A variant's gate against the champion may fail while its gate against PubEval passes; both are recorded.

## Related Guidelines

**Guidelines (Y###, PY###) - what to follow:**

- **PY611-NUMPY-PANDAS**: the expert inputs are computed for a whole batch of positions and all rolls at once.
- **PY614-LAZY-IMPORTS**: the names of the models are read without importing numpy.
- **PY301-FROZEN-DATACLASSES**: the network and the model stay frozen values with read-only arrays.
- **PY507-CUSTOM-EXCEPTIONS**: a refused model name is its own error.
- **Y414-PROPERTY-TESTING**: the bounds, the side swap and the raw block of the expert inputs.
- **Y415-TDD**: every piece was written after the tests that describe it.

**Anti-patterns (Z###, PZ###) - what to avoid:**

- **Z400-MAGIC-NUMBERS**: every scale, mask and shift of the encoding is a named constant.
- **PY600-PREMATURE-OPTIMIZATION**: the one-layer learner stays as it was; only the encoding, which runs for every candidate position, was made fast, and after it was right.

## References

- `backend/ai/src/backgammon_ai/td/expert.py`, `td/encodings.py`, `td/network.py`, `td/model.py`, `model_names.py`, and `backend/training/src/backgammon_training/`
- `.knowledge/03-ai/19-td-variants.md`
- Gerald Tesauro, "Programming Backgammon Using Self-Teaching Neural Nets", Artificial Intelligence 134, 2002, which describes TD-Gammon's hand-crafted inputs
- Richard S. Sutton and Andrew G. Barto, *Reinforcement Learning: An Introduction*, second edition, 2018, section 16.1
