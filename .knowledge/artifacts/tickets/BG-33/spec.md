# Spec: PubEvalPolicy

**File:** `.knowledge/artifacts/tickets/BG-33/spec.md`
**Task ID:** BG-33
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Add `PubEvalPolicy` to `backgammon_ai`: a bot that plays by Gerald Tesauro's PubEval, the linear evaluation function he published on rec.games.backgammon in February 1993 as a common benchmark opponent for backgammon programs.
  - For each legal play, it encodes the resulting position the way the reference's `setx()` does (122 inputs), scores it the way the reference's `pubeval()` does (race or contact weights, chosen on the position before the move), and plays the best one, breaking ties by play id.
  - The published weights ship verbatim as data, in `backgammon_ai/policies/pubeval_weights.py`, with their source and licence.
  - The evaluator's steps are public functions, for the search of M3 and the learning curve of M4.
  - Its cube behaviour is the M2 baseline that the heuristic bot shares (BG-32), in one small module; resignation offers are answered by ADR-012's rule, as for every policy bot.
  - It registers in the arena as `pubeval`.
- **Problem.** Every later bot is measured against PubEval: the M4 gating promotes a TD network only if it beats PubEval with 95% confidence (SM-11, UAT-23), and the M5 leaderboard reports points per game against it (FR-313). A benchmark is only worth something if it is the published one, so the weights must be the published numbers, the encoding the reference's, the scores the reference's up to its rounding, and the choices the same; and the bot must be fast and deterministic enough for runs of 10,000 games.
- **Goals.**
  - Fidelity: the encodings and scores of the compiled reference, on positions that exercise every one of the 244 weights.
  - A sanity check in the arena: PubEval beats Random with 95% confidence.
  - A pure, stateless, picklable policy that decides in well under a millisecond on average.
  - Provenance: where the weights come from, how they were checked, and who to credit.

## Success Criteria

- **S001-REFERENCE-ENCODING**: `PubEvalPolicy` encodes positions as the reference's `setx()` does and applies the published race and contact weights to choose a play (AC 1).
- **S002-REFERENCE-VECTORS**: encodings and scores match the compiled reference on a set of test positions (the opening, races, contact, checkers on the bar, bear-offs, and positions that exercise every weight), and so do the plays chosen (AC 2).
- **S003-BEATS-RANDOM**: `uv run backgammon-arena pubeval random --games 1000 --seed 1` gives a win-rate interval whose lower end is above 50% (AC 3).
- **S004-ARENA-RESULTS-RECORDED**: the results against Random, with and without duplicate dice, are recorded for the pull request; the run against Heuristic is recorded once BG-32 lands (AC 4).
- **S005-CUBE-BASELINE**: cube decisions follow the same documented baseline as Heuristic until `CubeStrategy` arrives in M4 (AC 5).
- **S006-QUALITY-GATES**: `make check`, `make test-properties`, `make docs` and `uv run lint-imports` pass; backend coverage stays at least 90%, the engine at 100% and the AI package at 100% (DoD).
- **S007-DOCUMENTED**: reST docstrings; a PubEval page in the "AI players" chapter, the bot ladder and the indexes updated; Tesauro credited in the root README's credits and in the chapter (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-WEIGHTS-AS-DATA**: `backgammon_ai/policies/pubeval_weights.py` holds the published weights verbatim (Q003, Q004):
  - `RACE_WEIGHTS` and `CONTACT_WEIGHTS`, two tuples of `INPUTS` (122) floats, in the reference's input order;
  - parsed at import from text blocks that copy `WT.race` and `WT.cntc` number for number, five to a line (one line per point);
  - the module's docstring gives the source, how it was checked, and the licence.
- **F002-POSITION**: `pubeval_position(board, side) -> PubEvalPosition` returns the reference's 28-slot `pos[]` array for `side` to play (Q005, M001):
  - slots 1 to 24: the points in `side`'s numbering, its checkers positive, the opponent's negative;
  - slot 25: `side`'s checkers on the bar; slot 0: the opponent's, negative;
  - slot 26: `side`'s checkers borne off; slot 27: the opponent's, negative.
- **F003-INPUTS**: `pubeval_inputs(position) -> tuple[float, ...]` returns the 122 inputs exactly as `setx()` sets them (L001).
- **F004-RACE**: `is_race(position) -> bool` tells whether the position is a race: no contact, so every checker of the side to play, its bar included, has passed every checker of the opponent, its bar included (Q006).
- **F005-SCORE**: `pubeval_score(position, *, race) -> float` returns what `pubeval()` returns: 99,999,999 when all 15 of the side's checkers are off; otherwise the dot product of the inputs with the race weights or the contact weights (L002, Q008, Q009).
- **F006-PLAY-SCORES**: `play_scores(board, side, plays) -> tuple[float, ...]` scores the position after each play, in order, with the weights the position before the plays calls for (L003, Q007).
- **F007-POLICY**: `PubEvalPolicy()` implements `Policy` (ADR-012):
  - `choose_play` returns the id of the play with the highest score; among equal scores, the lowest id (Q010);
  - `cube_action` and `respond_double` follow the baseline cube rule (F008);
  - it holds no state (`__slots__ = ()`), so it is picklable and its decisions depend only on the request.
- **F008-CUBE-BASELINE**: `backgammon_ai/policies/cube_baseline.py` holds the baseline cube rule of the M2 policy bots, as two functions of the request (Q011):
  - `baseline_cube_action(request) -> CubeAction`: never double (`ROLL`);
  - `baseline_double_response(request) -> DoubleResponse`: always take (`TAKE`).
- **F009-RESIGNATIONS**: resignation offers are answered by ADR-012's shared rule, through `policy_decision`; PubEval never offers to resign. Nothing is added for this.
- **F010-EXPORTS**: `PubEvalPolicy` is exported by `backgammon_ai.policies` and by the package root. The evaluator functions, `PubEvalPosition` and the baseline functions stay in their modules (Q012).
- **F011-ARENA-BOT**: `REGISTRY` gains `PolicyBot(name="pubeval", ...)`, built with `lambda _source: PubEvalPolicy()` (Q013).
- **F012-DOCS**: `.knowledge/03-ai/05-pubeval.md`, the chapter's index, the bot ladder, the master index's chapter line, the root README's credits, and the AI package's README (Q016).

**Non-Functional Requirements**

- **N001-FIDELITY**: inputs within 1e-7 and scores within a relative 1e-6 (an absolute 1e-5 near zero) of the compiled reference's; the same play chosen on every reference request (Q009).
- **N002-PURE-AND-STATELESS**: every function is pure (PY302); the policy holds nothing, so a pickled copy decides the same, in-process or in a spawned worker (ADR-012).
- **N003-SPEED**: measured on 3,479 requests met in 40 random games (24 plays each on average, 518 at most), at a load average of about 5.5: 74 µs per decision on average, 44 µs at the median, 1.5 ms for the largest. That is well inside any agent deadline, and of the order of the engine's own work per request (41 µs to generate the legal plays) (Q007, Q008).
- **N004-NO-NEW-DEPENDENCIES**: the standard library and the engine only; numpy is not added (Q008).
- **N005-TYPES-AND-DOCS**: mypy `--strict` with no `Any`; reST docstrings on every public name (PY400, PY401), with runnable examples where they help (Y413).
- **N006-COVERAGE**: the AI package stays at 100% line and branch coverage.
- **N007-PROVENANCE**: the reference itself never enters the repository; its source, its checksums and how the vectors were made are recorded here (Q001, Q015).

**Dependencies**

- **D001-AI-CONTRACTS** (BG-20): `Policy`, `CubeAction`, `DoubleResponse`, `policy_decision`, `DecisionRequest`, `Action`, `pending_decision`, `answer_resignation`; `PolicyPool` for the spawn test.
- **D002-ARENA** (BG-31): `REGISTRY`, `PolicyBot`, `main`, `play_series`, `Series`, `summarize`; its hand-off notes (register `pubeval` as a `PolicyBot`; "beats Random with 95% confidence" means the win-rate interval's lower end is above 50%; use `--duplicate` with an even `--games`).
- **D003-ENGINE**: `Board`, `Side`, `Play`, `PlayId`, `legal_plays`, `apply_play`, `flip`, `starting_board`, `encode_position_id`, `decode_position_id`, `BAR`, `OFF`, `POINTS`; the engine tests' `strategies` for the properties.
- **D004-REFERENCE**: Tesauro's `pubeval.c`, `WT.race` and `WT.cntc` (Q001), compiled outside the repository to make the test vectors (Q015).
- **D005-PARALLEL-TICKETS**: BG-32 (HeuristicPolicy) works in `backend/ai/src/backgammon_ai/policies/` and the arena's registry at the same time, and settles the cube baseline (Q011); BG-24 (`backend/server/`) and BG-25 (the frontend, `contracts/`, `ci.yml`) too. This ticket does not touch `backend/server/`, the frontend, `contracts/` or CI; shared files get small, additive edits (Q014).
- **D006-DOWNSTREAM**: the M4 gating plays the TD network against `PubEvalPolicy` over 10,000 duplicate-dice games; the M5 leaderboard reports points per game against it; the M3 search may use the evaluator functions.

**Edge Cases**

- **E001-SINGLE-PLAY**: a roll with one legal play (the empty play included) is forced: `policy_decision` answers it without asking the policy. Asked anyway, `choose_play` returns 0.
- **E002-ALL-OFF**: a play that bears off the side's last checker scores 99,999,999, the reference's "best possible move".
- **E003-BAR-AFTER-THE-PLAY**: checkers the side could not enter stay on its bar; the reference does not encode them (slot 25 is not an input).
- **E004-HITS**: a hit sends the opponent's blot to its bar: the blot's input goes, and the opponent's bar input grows by a half. A play may hit more than once.
- **E005-CONTACT-BROKEN-BY-THE-PLAY**: the weights follow the position before the move, so a play that breaks contact is still scored with the contact weights, as the reference says.
- **E006-BLACK-TO-PLAY**: the position is always seen from the side to play, so Black's positions are encoded as White's mirror images are.
- **E007-TALL-STACKS**: a stack of `n ≥ 4` checkers sets its last input to `(n − 3) / 2`, up to 6 for all 15 on one point.
- **E008-NOT-ENCODED**: the opponent's made points (two or more checkers), the side's checkers on the bar and the opponent's borne-off checkers have no input: positions that differ only there score the same.
- **E009-TIES**: equal scores go to the lowest play id, the first in `legal_plays()` order.
- **E010-OTHER-VARIANTS**: PubEval is defined for 15 checkers a side, the only variant the engine registers. The engine tests' generated variants (1 to 15 checkers) are encoded the same way; the policy still returns a legal play.

**Out of Scope**

- The cube strategy (Janowski, match-equity take points): M4. The baseline rule's content belongs to BG-32's spec (Q011).
- Arena runs against Heuristic: they need BG-32; the command is ready (`uv run backgammon-arena pubeval heuristic --games 1000 --seed 1`).
- Wiring PubEval into the server (a selectable opponent, a process-pool agent): the platform lane decides which bots people can pick.
- numpy, batched evaluation and an engine function that returns each legal play's resulting board: M3 and M4 (Q007, Q008).
- Any tuning or retraining of the weights: PubEval is a fixed benchmark.

## Technical Approach

- **Strategy.** Test-first (Y415): the weights module, then the encoder, the score and the race test against the reference vectors, then `play_scores` against the engine's `apply_play`, then the policy, the shared cube baseline and the arena registration, then the measured runs and the docs.
- **Fidelity first.** The functions mirror the reference's two functions (`setx`, `pubeval`) one to one, in double precision. The test vectors come from the compiled reference, fed with positions converted from the engine's boards independently of the code under test (Q015).
- **Asking the engine.** The legal plays come from the request (`legal_plays()` order, ADR-003); the moves and their hit flags come from the engine's plays. The policy applies those moves to the reference's position array instead of building boards (Q007), and a property ties the two together.
- **No new dependency.** Pure Python with `math.sumprod` (C-implemented, extended-precision accumulation): measured faster than the engine work around it, so numpy would not pay for itself here (Q008, PY611).
- **Integration points.**
  - New: `backend/ai/src/backgammon_ai/policies/pubeval.py`, `pubeval_weights.py`, `cube_baseline.py`; `backend/ai/tests/test_pubeval.py`, `test_cube_baseline.py`, `pubeval_vectors.json`.
  - Changed in the AI package: `policies/__init__.py`, `__init__.py` (exports and docstrings), `arena/registry.py` (one entry, docstrings), `tests/test_arena_registry.py` and `tests/test_arena_cli.py` (assertions that assumed `random` was the only bot), `README.md`.
  - Docs: `.knowledge/03-ai/05-pubeval.md`, `03-ai/index.md`, `03-ai/03-bot-ladder.md`, `.knowledge/index.md`, the root `README.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the AI package depends on the engine; numpy would be allowed, but is not needed)
- `ADR-003 - Server-authoritative legal-move graph` (a play is named by its id among `legal_plays()`)
- `ADR-012 - Policy/Agent split and the process pool` (stateless, picklable policies; resignation answers; the fallback chain)

No new ADR: the choices below are local to one policy and recorded here.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y220-STRATEGY-PATTERN: PubEval is one more interchangeable `Policy`.
  - Y100-SINGLE-RESPONSIBILITY: the data, the evaluator, the policy and the cube baseline each have their own module or function.
  - Y314-MAGIC-NUMBERS: the slots of the position array, the 122 inputs, the 15 checkers and the all-off score are named constants.
  - Y231-REGISTRY-PATTERN: one registry entry.
  - Tests: Y404-PARAMETRIZE (one case per reference vector), Y414-PROPERTY-TESTING (agreement with the engine, mirror symmetry, legality, determinism, picklability), Y406-INTEGRATION-TESTS (the spawned worker, the arena), Y413-DOCTEST, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:** Z113-SPECULATIVE-GENERALITY (no injectable weights, no batch API, no numpy), Z300-TESTING-IMPLEMENTATION and Z303-OVER-MOCKING (real requests, real plays, the compiled reference's numbers), Z305-SLOW-TESTS (short arena runs).
- **Python:** PY302-PURE-FUNCTIONS (every evaluator function), PY611-NUMPY-PANDAS (considered and measured, deferred to the TD network: Q008), PY600-PREMATURE-OPTIMIZATION and PY601-PROFILE-FIRST (the speed choices are measured), PY610-BUILT-INS (`math.sumprod`, `max` with a key), PY108-FINAL, PY606-SLOTS, PY201-PUBLIC-API, PY400 to PY405.
- **Python anti-patterns avoided:** PZ201-GLOBAL-STATE (the weights are immutable module constants), PZ113-MIXED-SYNC-ASYNC (the policy is synchronous and CPU-only).

## Detailed Component Design

- **C001-WEIGHTS**: `policies/pubeval_weights.py`.
  - **A001-WEIGHTS**: `INPUTS: Final = 122`; `RACE_WEIGHTS: Final[tuple[float, ...]]`; `CONTACT_WEIGHTS: Final[tuple[float, ...]]`.
  - The numbers are kept as the published text, so that they can be compared with the source number for number; the docstring explains the layout (one line per point, from the 24-point down, then the bar and borne-off weights).
  - **Follows:** Y314, PY108. **Avoids:** PZ201.
- **C002-EVALUATOR**: `policies/pubeval.py`, the reference's two functions and what the policy needs around them.
  - **A002-POSITION-TYPE**: `type PubEvalPosition = tuple[int, ...]` (M001).
  - **A003-PUBEVAL-POSITION**: `pubeval_position(board: Board, side: Side) -> PubEvalPosition` (Q005).
  - **A004-IS-RACE**: `is_race(position: Sequence[int]) -> bool` (Q006).
  - **A005-PUBEVAL-INPUTS**: `pubeval_inputs(position: Sequence[int]) -> tuple[float, ...]` (L001).
  - **A006-PUBEVAL-SCORE**: `pubeval_score(position: Sequence[int], *, race: bool) -> float` (L002).
  - **A007-PLAY-SCORES**: `play_scores(board: Board, side: Side, plays: Sequence[Play]) -> tuple[float, ...]` (L003).
  - Positions are trusted, as the reference trusts its caller: they come from `pubeval_position`, and the functions do not re-check them in the hot loop.
  - **Follows:** PY302, PY610, PY607. **Avoids:** Z113.
- **C003-POLICY**: `PubEvalPolicy(Policy)` in `policies/pubeval.py`.
  - **A008-CHOOSE-PLAY**: `choose_play(request) -> PlayId` (L004).
  - **A009-CUBE**: `cube_action(request)` and `respond_double(request)` delegate to C004.
  - `__slots__ = ()`; no constructor argument.
  - **Follows:** Y220, PY302, PY606. **Avoids:** PZ201, PZ113.
- **C004-CUBE-BASELINE**: `policies/cube_baseline.py`.
  - **A010-BASELINE**: `baseline_cube_action(request: DecisionRequest) -> CubeAction` and `baseline_double_response(request: DecisionRequest) -> DoubleResponse`.
  - One place for the rule that the heuristic and PubEval bots share until M4 (Q011).
  - **Follows:** Y100, PY302. **Avoids:** Z107 (no duplicated rule).
- **C005-WIRING**: `policies/__init__.py` and the package root export `PubEvalPolicy`; the arena's `REGISTRY` gains `pubeval`; the import contracts already cover the new modules (`backgammon_ai.policies` is a source of "The AI contracts stay light" and forbidden to the server's application).

**Module graph** (acyclic, Z101): `pubeval_weights` imports nothing of the package; `cube_baseline` imports `decisions` and `policy`; `pubeval` imports `pubeval_weights`, `cube_baseline`, `decisions`, `policy` and the engine; `policies/__init__` imports `random_policy` and `pubeval`; `arena.registry` imports `policies`.

**Algorithms**

- **L001-SETX**: start from 122 zeros. For each `j` from 1 to 24, with `n = pos[25 − j]` and `k = 5·(j − 1)`:
  - `n = −1`: `x[k] = 1` (an opponent's blot);
  - `n = 1`: `x[k + 1] = 1` (a blot of the side to play);
  - `n ≥ 2`: `x[k + 2] = 1`, and `x[k + 3] = 1` when `n = 3`, or `x[k + 4] = (n − 3) / 2` when `n ≥ 4`.

  Then `x[120] = −pos[0] / 2` (the opponent's checkers on the bar) and `x[121] = pos[26] / 15` (the side's checkers borne off). The first group describes the side's 24-point, the last its 1-point.
- **L002-PUBEVAL**: if `pos[26] = 15`, return 99,999,999. Otherwise return `math.sumprod(weights, setx(pos))`, with `RACE_WEIGHTS` when `race` and `CONTACT_WEIGHTS` otherwise.
- **L003-PLAY-SCORES**:
  1. `start = pubeval_position(board, side)`; `race = is_race(start)`.
  2. For each play: copy `start`; for each move, take a checker off `move.from_point` (the bar is slot 25); if the move ends off the board, add one to slot 26; otherwise, if `move.hit`, empty the destination's blot and add the opponent's checker to its bar (slot 0 goes one lower), then add the checker to the destination.
  3. Score each resulting array with L002, in order.
- **L004-CHOOSE**: `scores = play_scores(request.game.board, request.side, request.plays)`; return the first index of the maximum, `max(range(len(scores)), key=scores.__getitem__)`, as a `PlayId`.

## Data Model

- **M001-PUBEVAL-POSITION**: `tuple[int, ...]` of 28 counts, the reference's `pos[]` for the side to play:

  | Slot | Holds | From the engine's board (`mine = board.counts(side)`, `theirs = board.counts(side.opponent)`) |
  |---|---|---|
  | 1 to 24 | point `p` in the side's numbering: its checkers positive, the opponent's negative | `mine[p] − theirs[25 − p]` (one of the two is zero) |
  | 25 | the side's checkers on the bar | `mine[BAR]` |
  | 0 | the opponent's checkers on the bar, negative | `−theirs[BAR]` |
  | 26 | the side's checkers borne off | `mine[OFF]` |
  | 27 | the opponent's checkers borne off, negative | `−theirs[OFF]` |

  - **V001-TRUSTED-POSITIONS**: positions are not re-validated: the board they come from is (the engine's `Board`), and the reference's functions take any array.
  - Immutable: a tuple. **Follows:** PY301 (values are immutable), PY319.
- **M002-WEIGHTS**: two tuples of 122 floats, in input order (L001); module constants, never changed.

## Testing Strategy

**Unit Test Scenarios**

- **U001-WEIGHTS**: both sets hold 122 weights; the first, last and a few spot values equal the published ones; every race weight of an opponent's blot and of the opponent's bar is 0, as published (F001).
- **U002-POSITION-MAPPING**: the starting position for White and for Black, written by hand from the reference's comments; a position with checkers on both bars and borne off on both sides; the fixture's positions, decoded from their Position IDs, give the fixture's arrays (F002, E006).
- **U003-INPUTS-MATCH-THE-REFERENCE**: for every reference position, the 122 inputs match within 1e-7 (F003, N001, E007, E008).
- **U004-SCORES-MATCH-THE-REFERENCE**: for every reference position, the scores with the race weights and with the contact weights match (F005, N001); all 15 off scores 99,999,999 with either set (E002).
- **U005-RACE**: the starting position is not a race; a position where the sides have passed is; a checker on either bar makes contact; the fixture's flags; checkers face to face across one point (F004).
- **U006-PLAY-SCORES-MATCH-THE-REFERENCE**: for every reference request, the scores of all its plays match the reference's, in `legal_plays()` order (F006, E003, E004, E005).
- **U007-CHOICES-MATCH-THE-REFERENCE**: for every reference request, `PubEvalPolicy` chooses the reference's play, by id and by notation (F007, S002).
- **U008-POLICY-CONTRACT**: it subclasses `Policy`; it never doubles and always takes; it keeps no instance dictionary; a single play gives id 0 (F007, F008, E001).
- **U009-RESIGNATIONS**: through `policy_decision`, its answer to a resignation offer is `answer_resignation`'s (F009).
- **U010-CUBE-BASELINE**: the baseline never doubles, whatever the match (money, match, a cube owned), and always takes (F008).
- **U011-EXPORTS-AND-REGISTRY**: `PubEvalPolicy` is exported by `backgammon_ai.policies` and the package root; `pubeval` is registered, summarised, and builds a `PubEvalPolicy` whatever its source (F010, F011).

**Property Test Scenarios** (Hypothesis, sized by the active profile)

- **U012-AGREES-WITH-THE-ENGINE**: for drawn positions and rolls, `play_scores` equals, exactly, the scores of the boards that the engine's `apply_play` returns (F006, Q007).
- **U013-MIRROR**: for drawn boards, `pubeval_position(flip(board), side.opponent) == pubeval_position(board, side)`; the side's counts add up to its checkers, the opponent's to minus its checkers (F002, E006).
- **U014-LEGAL-DETERMINISTIC-PICKLABLE**: for drawn positions and rolls with at least two plays: the chosen id is a valid play id and the first one with the highest score; a second call, a fresh policy and a pickled copy choose the same (F007, E009, N002, E010).

**Integration Test Scenarios**

- **I001-SPAWNED-WORKER**: a one-worker `PolicyPool` (spawn) decides a request exactly as the policy does in-process (N002).
- **I002-ARENA-SMOKE**: `main(["pubeval", "random", "--games", "10", "--seed", "1"])` exits 0 and reports 10 games; a duplicate run of 4 games reports 2 pairs; the help lists `pubeval` (F011).
- **I003-BEATS-RANDOM-SHORT**: 50 seeded games against Random through `play_series`: the win-rate interval's lower end is above 50% (S003, in the regular suite).
- **I004-GATES**: `uv run backgammon-arena pubeval random --games 1000 --seed 1` (the lower end above 50%) and the same with `--duplicate`, recorded; `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files <changed files>` pass (S003, S004, S006).

**Test Data Requirements**

- **T001-REFERENCE-VECTORS**: `backend/ai/tests/pubeval_vectors.json` (Q015):
  - 136 positions: 14 named (the opening for each side, contact with blots, both bars, races, a bear-off for each side, all 15 off, all 15 on one point, five opponent blots, stacks of every height, outfield stacks), 62 met in seeded random games, and 60 random boards with stacks of every height anywhere. Each has its Position ID and side, its `pos[]` array, its race flag, the reference's two scores and its non-zero inputs.
  - 116 requests: the start with each of the 21 rolls; 29 on the named positions (6-4, 3-3 and 2-1 on each one still in play, when the roll leaves a choice); and 66 met in seeded random games. Each has its Position ID, side and dice, its race flag, the reference's score of every play (2,658 plays in all), and the reference's choice by id and notation.
  - 66 of the positions and 41 of the requests are seen from Black's side.
  - Together they make every input non-zero and give both weight sets 122 linearly independent scored positions: every weight is checked.
- **T002-STATES**: `ai_test_matches`' states (a turn start, a double offered, a resignation offered) and hand-built requests (`hand_built`, `game_on`).
- **T003-DRAWN-POSITIONS**: the engine tests' `strategies` (`with_rolls`, `boards`, `dice_rolls`).

## Risk Assessment

- **R001-SINGLE-VERSUS-DOUBLE-PRECISION**: the reference computes in single precision, the policy in double. Two plays whose scores differ by less than single precision's rounding could be ordered differently. Impact low; probability very low: on the 116 reference requests the best play leads the next by at least 0.015, about 5,000 times the largest difference measured between the two computations (3.1e-6). Mitigation: Q009; the vectors check the choices too.
- **R002-TRANSCRIPTION**: a weight copied wrongly would bias every later gate. Impact high; probability low. Mitigation: the weights are the published text, number for number; two copies of the source agree; the reference vectors pin down all 244 weights (T001).
- **R003-BASELINE-CUBE-DIVERGES-FROM-BG-32**: BG-32 settles the baseline in parallel and may choose another rule. Impact medium (two bots with different cube behaviour, against AC 5); probability medium. Mitigation: one module that both bots call (Q011); the hand-off says how to reconcile.
- **R004-SHARED-FILE-CONFLICTS**: BG-32 edits the same registry, `policies/__init__.py`, the package root, the bot ladder, the chapter index and probably adds a `05-` page. Impact low; probability high. Mitigation: additive edits, listed in the report, with the renumbering to expect (Q014, Q016).
- **R005-ARENA-TIME**: PubEval adds its evaluation to every decision it makes in the arena. Impact low: measured, 1,000 games against Random took 10.8 s at a load average of about 6, because PubEval wins quickly (56 rolls a game on average, against 97 between two random bots). Mitigation: measured (N003); the regular suite plays 50 games (under a second).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-32, the M4 gating and the docs can rely on them.

### Q001-REFERENCE-SOURCE
**Question:** Which copy of PubEval is the reference, and how do we know it is the published one?

**Decision:** The original distribution files, checked against a second copy:
- **Primary:** Tesauro's distribution directory at Carnegie Mellon University, which his posting names (`https://www.cs.cmu.edu/afs/cs/project/connect/code/tesauro/`): `pubeval.c` (3,093 bytes, SHA-256 `2109c561be52a0df07e6cb22305ef64c569177e33be17a65eee6f9126088d957`), `WT.race` (1,099 bytes, `a3dec14814445d1c398bb0cd621f7b22c1b8a7909cead93ac1c9b6ca2ec94751`) and `WT.cntc` (1,098 bytes, `7e763c7cb6d17edad99d5a640fa73342cacdb31a600db24ad19bb0cef3266446`), all dated 10 February 1993.
- **Check:** the posting itself, "FTPable benchmark evaluation function" (rec.games.backgammon, 11 February 1993), with the three files inlined, in the newsgroup's archive at bkgm.com (`https://www.bkgm.com/rgb/rgb.cgi?view+610`). Its weights are the same, number for number (`WT.cntc` byte for byte; `WT.race` but for a blank line at its end), and its C code differs only in tabs and spaces.
- The files were read in full before use. They stay in the session's scratchpad: only the weights, as data, and the test vectors enter the repository.

**Rationale:** the CMU directory is where the posting tells readers to fetch the files, so it is the source; an independent copy guards against a damaged file. Comparing numbers as text rules out transcription errors.

**Impact:** the weights module and the vectors' `about` field cite both copies; this spec keeps the checksums.

### Q002-LICENCE-AND-CREDIT
**Question:** May the weights be redistributed, and how is Tesauro credited?

**Decision:** Yes. The posting attaches no licence terms: Tesauro "provided [it] as a public service to the backgammon programming community", inviting programmers to fetch and use it, and it is in the public domain. Tesauro is credited by name only, as Gerald Tesauro, in the weights module, the root README's new "Credits" section, the AI package's README and the PubEval page. No email address is reproduced: the C file's comment holds one, and only the weights are copied.

**Rationale:** the ticket asks to credit the source in the README (DEP-12); the project's rule is to credit people by name only.

**Impact:** the root README gains a "Credits" section (PubEval, and GNU Backgammon, whose board layout and ID formats the engine already follows), as the approved plan's README outline foresees.

### Q003-WEIGHTS-AS-DATA
**Question:** In what form do the weights enter the repository?

**Decision:** A Python module, `backgammon_ai/policies/pubeval_weights.py`, whose two text blocks copy `WT.race` and `WT.cntc` number for number (`.00000`, `-.17160`, …), five to a line, one line per point, plus a last line of two. They are parsed once at import into `RACE_WEIGHTS` and `CONTACT_WEIGHTS`, tuples of 122 floats.

**Rationale:**
- Keeping the published spelling makes the data checkable against its source by eye or by `split()`, which a reformatted literal (`0.0`, `-0.1716`) would not be.
- A module carries its source and licence in its docstring, needs no file I/O and no package-data configuration, and is imported by spawned workers for free; JSON could hold no comment.
- Five to a line follows the encoding: each line is one point's five inputs.

**Impact:** the tests check the count, spot values and the zeros of the race set; the reference vectors check every weight's effect.

### Q004-WEIGHT-LAYOUT
**Question:** Which input does each weight belong to?

**Decision:** The reference's own order, unchanged: weights `5(j − 1)` to `5(j − 1) + 4` belong to the point `pos[25 − j]`, for `j` from 1 to 24, so the first five describe the side's 24-point and the last five its 1-point; weight 120 the opponent's checkers on the bar; weight 121 the side's checkers borne off.

**Rationale:** any reordering would be one more thing to get wrong; `setx()` is implemented as written (L001).

**Impact:** the docstrings and the PubEval page give this layout.

### Q005-POSITION-MAPPING
**Question:** How does the engine's board become the reference's `pos[]`?

**Decision:** From the side to play's point of view (M001): slot `p` (1 to 24) is `mine[p] − theirs[25 − p]`, slot 25 `mine[BAR]`, slot 0 `−theirs[BAR]`, slot 26 `mine[OFF]`, slot 27 `−theirs[OFF]`.

**Rationale:** the reference's comment fixes the convention: "Elements 1-24 correspond to board locations 1-24 from computer's point of view, i.e. computer's men move in the negative direction from 24 to 1"; the computer's men are positive and the opponent's negative; element 25 is the computer's bar, 0 the opponent's, 26 the computer's men off and 27 the opponent's. The engine already counts each side in its own numbering, from 24 down to 1, with the opponent's point `25 − p` facing ours, so the side to play is the reference's "computer".

**Impact:** the hand-written mappings of U002 pin the convention against the reference's comment; the mirror property (U013) ties White's view to Black's.

### Q006-RACE-OR-CONTACT
**Question:** When are the race weights used?

**Decision:** When the position **before** the move has no contact, as the reference requires ("race ... should be set based on the INITIAL position BEFORE the move"). There is no contact when every checker of the side to play, its bar included, has passed every checker of the opponent, its bar included: in `pos[]`, the highest slot from 1 to 25 that holds the side's checkers is below the lowest slot from 0 to 24 that holds the opponent's. A side with no checker left on the board or the bar contacts nothing.

**Rationale:** "race" means "no contact" in the reference's words; this is the standard definition, and the one the resignation rule already uses for contact (ADR-012).

**Impact:** every play of a request is scored with one weight set, even a play that breaks contact (E005).

### Q007-RESULTING-POSITIONS
**Question:** How does the policy get the position after each legal play?

**Decision:** It applies the play's moves to the reference's position array (L003): each move takes a checker from its starting slot to its destination, or off the board, and a move the engine marked as a hit sends the opponent's blot to its bar. It does not call the engine's `apply_play`.

**Rationale:** the plays are the engine's legal plays, with their hit flags: the policy decides nothing about legality. `apply_play` checks each move again with `legal_moves` and builds a validated `Board` after each one, which made a decision about ten times slower in a measurement on 3,479 decisions from 40 random games (640 µs instead of 63 µs). A property (U012) checks that both always give the same scores.

**Impact:** about 2.6 µs per play. An engine function that returns each legal play's resulting board without re-checking it would serve this policy, the TD network and the server; that belongs to an engine ticket (Out of Scope).

### Q008-NUMPY
**Question:** Should the evaluation use numpy (allowed by ADR-002, suggested by PY611)?

**Decision:** No. The dot product uses `math.sumprod`, and numpy is not added.

**Rationale:** measured on the same 3,479 decisions (24 plays each on average), in prototypes outside the repository: 63 µs per decision in pure Python, 40 µs with a vectorised numpy encoder and a matrix product (numpy 2.5.5), while generating one roll's legal plays alone takes about 31 µs, and an arena game makes three such calls a turn. numpy would save about 23 µs on each of PubEval's 25 or so decisions in a game against Random, about 0.6 ms of a game that takes about 11 ms (1,000 games in 10.8 s): roughly 5%, for a compiled dependency of about 20 MB in every image that installs the AI package. `math.sumprod` is implemented in C and accumulates in extended precision. PY611 applies where the arithmetic dominates: the TD network of M4 (ADR-013, planned) will bring numpy for its 196-80-5 matrix products.

**Impact:** `backgammon-ai` still depends on the engine only (its packaging test stays as it is); `uv.lock` does not change.

### Q009-ARITHMETIC-AND-TOLERANCES
**Question:** The reference computes in single precision; how closely must the scores match?

**Decision:** The policy computes in double precision. The tests compare inputs within an absolute 1e-7, and scores within a relative 1e-6 or an absolute 1e-5, whichever is larger. The all-off score is the reference's literal, 99,999,999 (its `float` return rounds it to 100,000,000, within the relative tolerance). Choices must be identical.

**Rationale:** single-precision rounding of the reference depends on the compiler and the machine (fused multiply-adds, or the x87's extended precision on the computers of 1993), so there is no single bit pattern to copy; double precision is closer to the exact linear function. Measured against the vectors: inputs differ by at most 2.8e-8 (k/15 rounded to single precision), scores by at most 3.1e-6, a third of the tolerance; the best play of every reference request leads the next by at least 0.015.

**Impact:** U003, U004, U006 use these tolerances; U007 requires exact choices.

### Q010-TIE-BREAK
**Question:** Which play wins when several score the same?

**Decision:** The one with the lowest play id, which is the first in `legal_plays()` order: `max(range(n), key=scores.__getitem__)` returns the first maximum.

**Rationale:** deterministic, and what a C loop keeping the first strictly better score does; the reference leaves the choice among positions to its caller.

**Impact:** U014 checks that the chosen play is the first with the highest score.

### Q011-CUBE-BASELINE
**Question:** How does PubEval handle the cube before the M4 `CubeStrategy`, given that BG-32 settles the baseline at the same time?

**Decision:** PubEval calls a small shared module, `backgammon_ai/policies/cube_baseline.py`, that both bots can use: `baseline_cube_action` never doubles (`ROLL`), and `baseline_double_response` always takes (`TAKE`), as the random bot does. BG-32 owns the rule's content: if its spec settles another rule, it replaces these two functions' bodies (or PubEval switches to BG-32's functions), and PubEval follows without another change. Resignation offers are answered by ADR-012's shared rule.

**Rationale:**
- The blueprint's open question puts the baseline in BG-32's spec, and BG-33's acceptance criteria require the same baseline as Heuristic. One module that both bots call is the only way to keep them equal whatever BG-32 decides.
- PubEval cannot judge the cube: Tesauro wrote that it "can only be used for move selection, not doubling decisions". Of the rules that need no evaluation, never doubling and always taking is the simplest, the random bot's already, and it lets every game be decided on the board.
- The functions take the whole request (the board, the cube, the score), so any baseline rule fits behind them.

**Impact:** `test_cube_baseline.py` tests the rule; PubEval's own tests check that it follows it. The report tells BG-32 how to reconcile.

### Q012-PUBLIC-API
**Question:** What does this ticket make public?

**Decision:**
- `PubEvalPolicy`, exported by `backgammon_ai.policies` and the package root, like `RandomPolicy`.
- The evaluator, public in `backgammon_ai.policies.pubeval`: `PubEvalPosition`, `pubeval_position`, `is_race`, `pubeval_inputs`, `pubeval_score` and `play_scores`. The weights, public in `backgammon_ai.policies.pubeval_weights`. The cube baseline, public in `backgammon_ai.policies.cube_baseline`.
- None of these is re-exported by `policies/__init__.py` or the root, whose names are the bots.

**Rationale:** the M3 search and the M4 learning curve may score positions with PubEval without playing it; tests need the steps by name. The root's API stays about bots and contracts.

**Impact:** `from backgammon_ai import PubEvalPolicy`; `from backgammon_ai.policies.pubeval import play_scores`.

### Q013-ARENA-REGISTRATION
**Question:** How does PubEval join the arena?

**Decision:** `PolicyBot(name="pubeval", summary="Plays the play that Tesauro's PubEval scores best; never doubles, always takes.", build=lambda _source: PubEvalPolicy())`, after `random`. The registry's own tests that assumed `random` was the only bot now check that it is registered, and that adding a bot keeps the others; the help test no longer depends on the column width, which grows with the longest name.

**Rationale:** BG-31's extension point; PubEval is deterministic, so it ignores its seeded source.

**Impact:** `uv run backgammon-arena pubeval random`; BG-32 adds `heuristic` next to it, and the order becomes the ladder's (random, heuristic, pubeval).

### Q014-SHARED-FILES
**Question:** Which shared files change, and how?

**Decision:** small, additive edits only:
- `backgammon_ai/policies/__init__.py`: the `PubEvalPolicy` import and export, and the docstring's list of bots;
- `backgammon_ai/__init__.py`: the `PubEvalPolicy` import and export, and one sentence of the docstring;
- `backgammon_ai/arena/registry.py`: the `pubeval` entry, the `PubEvalPolicy` import, the doctest's names and `REGISTRY`'s docstring;
- `backend/ai/tests/test_arena_registry.py` and `test_arena_cli.py`: three assertions that assumed `random` was the only bot or a fixed column width;
- `backend/ai/README.md`, the root `README.md` (a "Credits" section), `.knowledge/index.md` (the AI chapter's line), `.knowledge/03-ai/index.md` and `03-bot-ladder.md`.

`backend/ai/pyproject.toml`, `uv.lock` and the root `pyproject.toml` do not change: no dependency is added, and the existing import contracts already cover `backgammon_ai.policies`.

**Rationale:** BG-32 and BG-24/BG-25 run in parallel; additive edits keep the merges mechanical.

**Impact:** each edit is listed in the hand-off, with the conflicts to expect against BG-32.

### Q015-TEST-VECTORS
**Question:** How are the reference vectors made, and what do they contain?

**Decision:**
- The reference was compiled outside the repository with a small driver: `cc -std=gnu89 -O0 -ffp-contract=off` (Apple clang 21, arm64), so the C code computes in single precision without fused multiply-adds. The driver calls the reference's `rdwts()`, which reads `WT.race` and `WT.cntc`, then reads lines of 29 integers (`race` and `pos[0..27]`) and prints `pubeval(race, pos)` and the 122 values of `x[]` after `setx(pos)`, with `%.9g`. It only computes: it writes no file, runs nothing and opens no connection.
- A generator, also outside the repository, builds the positions with the engine, converts them to `pos[]` with its own conversion written from the reference's comment, works out each race flag itself, runs the compiled reference on every position (with both weight sets) and on the position after every legal play of each request (with the flag of the position before it), and writes `backend/ai/tests/pubeval_vectors.json` (T001). It never imports the code under test.
- Coverage was checked when they were made: every one of the 122 inputs is non-zero somewhere, and the scored inputs have rank 122 for each weight set (271 race positions, 2,657 contact positions), so the scores determine every weight.

**Rationale:** vectors from the compiled reference test the code against the source itself, not against a second reading of it; independent conversion means the vectors cannot inherit a mapping bug.

**Impact:** about 100 KB of JSON, one entry per line; the file's `about` field says how it was made.

### Q016-DOCS
**Question:** Where is PubEval documented?

**Decision:**
- `.knowledge/03-ai/05-pubeval.md`: where PubEval comes from, the position array and the 122 inputs, race or contact, scoring and choosing, the cube and resignations, how the code matches the reference, its speed and its strength, and how it is tested.
- The chapter's `index.md`; the bot ladder (PubEval is done, and the gate's result); the master index's chapter line; the root README's credits; the AI package's README.

**Rationale:** the ticket's DoD (the AI docs page, the README credits); the chapter is mirrored into the docs site.

**Impact:** BG-32 probably adds a page of its own; numbered in ladder order, the heuristic's page would come first, so one of the two `05-` pages is renumbered when both land.
