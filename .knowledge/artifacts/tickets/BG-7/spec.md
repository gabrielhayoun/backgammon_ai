# Spec: Engine value objects and invariants

**File:** `.knowledge/artifacts/tickets/BG-7/spec.md`
**Task ID:** BG-7
**Created:** 2026-12-23
**Status:** Implemented

---

## Overview

- **Summary.** Build the immutable vocabulary of `backgammon_engine`: sides, point numbers, dice, checker moves, plays, the board, the cube, variants, match settings, and game and match state. Every value checks its invariants when it is built and raises an exception from one engine-wide hierarchy. The ticket also sets up the Hypothesis profiles, the shared strategies and the 100% branch-coverage gate that the rest of the engine (BG-8 to BG-12) relies on.
- **Problem.** Move generation (BG-8, BG-9), the legal-move graph (BG-10), the codecs (BG-11) and the match decider (BG-12) all need the same small set of types. Without them, each ticket would invent its own tuples of integers (Z108), and nothing would stop an impossible position (a lost checker, a point held by both sides, dice in the wrong phase) from travelling through the engine.
- **Goals.**
  - Frozen, slotted value objects with `NewType`s and `Literal`s instead of bare primitives (PY301, PY319, PY105, PY107, PZ214).
  - Invariants written as code next to the data (PY127) and reported through one exception hierarchy (PY501, PY507).
  - A GNUBG-style board, stored in each side's own pip numbers, so that flipping the perspective is a swap.
  - Variants as data (Y231, FR-112), with only standard backgammon registered.
  - Hypothesis profiles for local runs, CI and nightly runs, and properties for checker conservation, pip arithmetic and mirror symmetry (Y414).

## Success Criteria

- **S001-VALUE-OBJECTS**: `Side`, `Dice`, `CheckerMove`, `Play`, `Board`, `Cube`, `MatchSettings`, `GameState` and `MatchState` exist. All but `Side` are frozen, slotted dataclasses; `Side` is an enum (Q001). Point numbers and variant names are `NewType`s.
- **S002-BOARD-REPRESENTATION**: `Board` stores two 26-slot count tuples, each indexed by its side's own pip numbers (0 = borne off, 1–24 = points, 25 = bar). `flip` swaps the two tuples, and flipping twice gives an equal board.
- **S003-INVARIANTS-ENFORCED**: building a value that breaks an invariant raises a subclass of `EngineError`. In particular: a negative count (`NegativeCountError`), a side without exactly the variant's checkers (`CheckerCountError`), a point held by both sides (`SharedPointError`), and dice present while no play is awaited, or missing while one is (`DicePhaseError`).
- **S004-VARIANT-REGISTRY**: a `Variant(start_layout, checkers_per_side)` registry holds standard backgammon and nothing else.
- **S005-PIP-COUNTS**: `pip_count(board, side)` works for both sides; the standard start gives 167 each.
- **S006-HYPOTHESIS-PROFILES**: profiles `dev` (the quick local default), `ci` (2,000 examples) and `nightly` (100,000 examples) are selected by the `HYPOTHESIS_PROFILE` environment variable, without code changes. CI runs the backend tests with `ci`.
- **S007-PROPERTIES-PASS**: Hypothesis properties for checker conservation, pip arithmetic and mirror symmetry pass.
- **S008-COVERAGE-AND-PURITY**: `uv run pytest backend/engine --cov` reports 100% branch coverage of `backgammon_engine` (Q016); `make test-backend` fails if the engine drops below 100% or the backend below 90%. The engine still declares no runtime dependency and passes the import-linter purity contract.
- **S009-DOCUMENTED**: every public module, class and function has a reStructuredText docstring, and its examples run as doctests. A knowledge chapter, `.knowledge/01-game-domain/`, explains the vocabulary and is mirrored into the docs site; `make docs` passes.

## Requirements Analysis

**Functional Requirements**

- **F001-SIDE**: `Side` has exactly two members, `WHITE` and `BLACK`. `side.opponent` returns the other member, so `side.opponent.opponent is side`.
- **F002-POINT-NUMBERING**: `points.py` defines `Point` (a `NewType` of `int`), `OFF = 0`, `BAR = 25`, `SLOTS = 26`, `POINTS` (the 24 points, 1 to 24), the `Counts` alias (`tuple[int, ...]`), `opposite(point)` (my point `p` is the opponent's point `25 - p`) and `counts_from(placements)`, which builds a 26-slot `Counts` from a sparse mapping such as `{24: 2, 13: 5}`.
- **F003-DICE**: `Dice(first, second)` holds two die faces from 1 to 6, in the order rolled; `is_double` tells whether they match. `DieFace` is `Literal[1, 2, 3, 4, 5, 6]` and `DIE_FACES` lists the faces.
- **F004-CHECKER-MOVE**: `CheckerMove(from_point, to_point, die, hit=False)` records one checker moved by one die, in the mover's own pip numbers, with the four fields ADR-003 gives to a graph edge. It rejects what is impossible on any board (V006 to V010); whether the move is legal on a given board is BG-8's job.
- **F005-PLAY**: `Play(moves=())` is the ordered tuple of checker moves of one turn: none, one, two, or up to four when every move uses the same die value (`MAX_MOVES_PER_PLAY = 4`).
- **F006-CUBE**: `Cube(value=1, owner=None)` holds a power of two from 1 upwards and its owner (`None` while centred); `is_centred` tells whether nobody owns it. `is_valid_cube_value(n)` is the shared power-of-two check.
- **F007-VARIANT-REGISTRY**: `Variant(name, start_layout, checkers_per_side)` describes a variant as data. `STANDARD` is standard backgammon (two checkers on the 24-point, five on the 13, three on the 8 and five on the 6; 15 per side). `VARIANTS` is a read-only mapping that holds only `STANDARD`, and `get_variant(name)` looks a name up.
- **F008-BOARD**: `Board(white, black, variant=STANDARD)` stores each side's counts in that side's own numbering, and the variant they belong to. `board.counts(side)` returns one side's counts. Construction checks V001 to V004.
- **F009-STARTING-BOARD**: `starting_board(variant=STANDARD)` returns the variant's start position: both sides get the variant's layout in their own numbering.
- **F010-FLIP**: `flip(board)` returns the board with the two sides' counts swapped, through `dataclasses.replace` (PY312). It keeps the variant; `flip(flip(board)) == board`.
- **F011-PIP-COUNT**: `pip_count(board, side)` returns the sum of point × count over points 1 to 24 and the bar (which counts 25); borne-off checkers count nothing.
- **F012-MATCH-SETTINGS**: `MatchSettings(length, crawford, jacoby, max_cube, variant=STANDARD)`, keyword-only. `length` is `None` for a money game. Construction checks V016 to V019.
- **F013-GAME-STATE**: `GameState(board, turn, cube=Cube(), dice=None)`, keyword-only: one game's position, the side whose turn it is, the cube and the dice. Its invariants are those of its parts (Q004).
- **F014-MATCH-STATE**: `Phase` has the six phases of ADR-004. `Score(white=0, black=0)` holds the points each side has won; `score.of(side)` reads one side. `MatchState(settings, phase, score=Score(), game=None)`, keyword-only, checks V021 to V023.
- **F015-ERROR-HIERARCHY**: `errors.py` defines one hierarchy rooted in `EngineError` (see C001); every invariant violation raises a specific subclass with a clear, actionable message (PY513).
- **F016-PUBLIC-API**: `backgammon_engine/__init__.py` re-exports the public names of every module, listed in an explicit, sorted `__all__`. Each module also declares its own `__all__` (PY201).
- **F017-HYPOTHESIS-PROFILES**: `backend/engine/tests/conftest.py` registers `dev`, `ci` and `nightly`, and loads the one named by `HYPOTHESIS_PROFILE` (default `dev`). Reusable strategies live in `backend/engine/tests/strategies.py`.
- **F018-COVERAGE-GATE**: `make test-backend` keeps the 90% backend gate and adds a second report that fails when `backgammon_engine` is below 100% branch coverage. The CI backend job sets `HYPOTHESIS_PROFILE=ci`.
- **F019-KNOWLEDGE-DOCS**: a chapter `.knowledge/01-game-domain/` with `index.md` and `01-engine-vocabulary.md`, listed in `.knowledge/index.md`, mirrored into the docs site as "Game domain" (`MIRRORED_SECTIONS` in `docs/conf.py`, plus a toctree in `docs/index.md` between "Getting started" and "Architecture").

**Non-Functional Requirements**

- **N001-PURITY**: the engine imports only the standard library and does no I/O (ADR-002); `lint-imports` and `deptry` stay green, and the package metadata declares no dependency.
- **N002-IMMUTABILITY**: value objects are `@dataclass(frozen=True, slots=True)` (PY301, PZ214) with tuple fields (PY319); changes go through `dataclasses.replace`, which re-runs validation (PY312). No validation mutates `self` (PZ213).
- **N003-TYPING**: mypy `--strict` passes on the source and the tests (PY118), with no `Any` (PY109). `Point` and `VariantName` are `NewType`s (PY105); die faces are a `Literal` (PY107); constants are `Final` (PY108); unions use `X | None` (PY110).
- **N004-DOCSTRINGS**: reStructuredText docstrings on every public module, class and function (PY400, PY401, PY402), summary line first (PY403), no repeated types (PY404), runnable examples on the functions (PY405), executed by pytest's doctest collection (Y413).
- **N005-ACTIONABLE-ERRORS**: each message names the value, the side or point involved, what was found and what is allowed (PY508, PY513).
- **N006-FAST-TESTS**: the local suite runs in a few seconds with the `dev` profile (Y411, Z305); strategies stay cheap so the `ci` profile adds seconds, not minutes.
- **N007-COVERAGE**: 100% branch coverage of `backgammon_engine` (AGENTS.md, Y416).
- **N008-BEHAVIOUR-LIGHT-DATACLASSES**: dataclasses hold data, validation and one-line accessors only; operations such as `flip`, `pip_count` and `starting_board` are pure module functions (PZ115, PY302).

**Dependencies**

- **D001-BG-4-SKELETON**: the uv workspace, the engine skeleton, the Makefile, the import-linter contract and the hooks (done in M0).
- **D002-HYPOTHESIS**: Hypothesis (6.177) is already in the `dev` dependency group; nothing new is installed.
- **D003-CI-APPROVAL**: the `ci.yml` change (one environment variable) is approved by the build plan, which lists the CI profile among the workflow changes.
- **D004-DOWNSTREAM-TICKETS**: BG-8, BG-9, BG-10, BG-11, BG-12 and BG-18 build on these types and profiles; the Q### decisions record what they can rely on.
- **D005-DOCS-STACK**: Sphinx, MyST and sphinx-autoapi build the mirrored chapter and the API reference with warnings as errors.

**Edge Cases**

- **E001-BAR-AND-OFF-NOT-SHARED**: both sides may have checkers on their bars, or borne off, at the same time; only points 1 to 24 can be "shared".
- **E002-BEAR-OFF-WITH-A-HIGHER-DIE**: `CheckerMove(from_point=3, to_point=0, die=5)` is valid on its own (whether the board allows it is BG-8's rule); `from_point=6, to_point=0, die=5` is not.
- **E003-BAR-ENTRY**: a move from the bar (25) with die `d` lands on point `25 - d`, which is the ordinary distance rule.
- **E004-EMPTY-PLAY**: `Play()` is valid: it is the play of a roll that allows no move.
- **E005-PARTIAL-DOUBLES**: a play of two or three moves that all use the same die value is valid (a double that could not be played in full).
- **E006-OTHER-CHECKER-COUNTS**: nothing hard-codes 15: a test-only variant with three checkers per side builds valid boards, and a 15-checker board is rejected for it.
- **E007-ALL-BORNE-OFF**: a side with every checker borne off has a pip count of 0.
- **E008-EVERYTHING-ON-THE-BAR**: a side with every checker on the bar has a pip count of 25 × checkers.
- **E009-CENTRED-CUBE-ABOVE-ONE**: a centred cube at 2 is accepted (Q005).
- **E010-CUBE-AT-THE-MAXIMUM**: a cube equal to `max_cube` is valid; one above it is not.
- **E011-NO-GAME-YET**: a `MatchState` without a game is valid in every phase but `AWAITING_PLAY`.
- **E012-ONE-POINT-MATCH**: `length=1` is a valid match.
- **E013-SEVERAL-VIOLATIONS**: when a board breaks several invariants, the first in the order of L001 is reported, and a board and its flip report the same error type.
- **E014-OPPOSITE-OF-BAR-OR-OFF**: `opposite(BAR)` and `opposite(OFF)` raise `InvalidPointError`: each side has its own bar and its own tray.
- **E015-UNKNOWN-VARIANT**: `get_variant("nackgammon")` raises `UnknownVariantError`, naming the registered variants.
- **E016-PLACEMENT-OUTSIDE-THE-BOARD**: `counts_from({26: 1})` raises `InvalidPointError` instead of silently dropping the checker.

**Out of Scope**

- Legality of moves and plays on a board, the bear-off and bar rules, and position keys (BG-8, BG-9).
- The legal-move graph and its node and edge types (BG-10).
- Position ID and Match ID codecs (BG-11).
- Commands, events, the transition table and the decider; the fields only the decider needs (seats, resignation level, Crawford flags, game number, opening-roll rules); the default maximum cube, PRD OQ-13 (BG-12).
- Notation (`13/7*`) and any text or JSON formatting; protocol models (BG-19).
- The nightly workflow that uses the `nightly` profile (BG-18).

## Technical Approach

- **Strategy.** Write each module test-first (Y415), from the leaves of the import graph upwards: errors and sides, point numbering, dice, moves and plays, the cube, variants, the board, then match state. Unit tests pin every invariant with parametrised cases (Y404); Hypothesis properties check the board operations over generated positions (Y414). The tooling (profiles, coverage gate, doctests) comes first, so every later step runs under it.
- **Technology.** Standard library only: `dataclasses`, `enum`, `typing`, `types.MappingProxyType`. Hypothesis and pytest are dev tools already in the lockfile.
- **Integration points.**
  - Root `pyproject.toml`: pytest gains `--doctest-modules` and a `pythonpath` entry for the engine's test helpers (Q012, Q013).
  - `Makefile`: `test-backend` gains the engine's 100% gate (Q014).
  - `.github/workflows/ci.yml`: the backend job sets `HYPOTHESIS_PROFILE: ci`.
  - `docs/conf.py` and `docs/index.md`: the new chapter is mirrored; sphinx-autoapi picks the new modules up on its own.
  - `.claude/rules/knowledge-docs.md`, `AGENTS.md` and the daily-workflow page are updated where they list the mirrored chapters or describe `make test-backend`.

### Related ADRs

- `ADR-001 - Toolchain and workspace` (uv workspace, the tooling these tests run under)
- `ADR-002 - Layering and package boundaries` (a pure engine with no dependencies and no I/O)
- `ADR-003 - Server-authoritative legal-move graph` (the fields of a checker move: from, to, die, hit)
- `ADR-004 - Event-sourced match decider` (the six phases; dice only while a play is awaited)
- No new ADR: the decisions below are local to the engine's data model and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: one concept per module.
  - Y231-REGISTRY-PATTERN: the variant registry.
  - Y105-OPEN-CLOSED: a new variant is a new registry entry, not a code change.
  - Y414-PROPERTY-TESTING, Y415-TDD, Y404-PARAMETRIZE, Y412-TEST-HELPERS, Y413-DOCTEST, Y400-TEST-NAMING.
- **Anti-patterns avoided:**
  - Z108-PRIMITIVE-OBSESSION: points, dice, moves and scores are types, not bare integers.
  - Z101-CIRCULAR-DEPS: the module graph is acyclic (C010).
  - Z202-PREMATURE-ABSTRACTION: no field is added for BG-12 before it is needed.
  - Z300-TESTING-IMPLEMENTATION and Z303-OVER-MOCKING: tests build real values and assert outcomes.
  - Z304-MISSING-EDGE-CASES: see E001 to E016.
- **Python:**
  - PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS, PY312-DATACLASS-REPLACE: every value object.
  - PY105-NEWTYPE and PY107-LITERAL-TYPES: `Point`, `VariantName`, `DieFace`.
  - PY108-FINAL: the constants.
  - PY127-DEFINE-CONTRACTS-IN-CODE: invariants checked in `__post_init__`.
  - PY501-EXCEPTION-HIERARCHY, PY507-CUSTOM-EXCEPTIONS, PY513-ERROR-MESSAGES: C001.
  - PY302-PURE-FUNCTIONS: `flip`, `pip_count`, `starting_board`, `opposite`, `counts_from`.
  - PY201-PUBLIC-API: `__all__` in every module.
  - PY400 to PY405: docstrings.
- **Python anti-patterns avoided:**
  - PZ214-MUTABLE-DATACLASS and PZ213-FROZEN-VIOLATION: no mutable value object, and no `object.__setattr__` workaround.
  - PZ115-DATACLASS-WITH-BEHAVIOR: dataclasses hold data, validation and one-line accessors only.
  - PZ201-GLOBAL-STATE: the registry is a read-only mapping.

## Detailed Component Design

- **C001-ERRORS**: `errors.py`, the engine's exception hierarchy.
  - Responsibilities: give every deliberate engine error a common root, and a specific class per kind of violation.
  - Hierarchy:

    ```text
    EngineError(Exception)
    ├── InvalidValueError(EngineError, ValueError)
    │   ├── InvalidPointError
    │   ├── InvalidBoardError
    │   │   ├── NegativeCountError
    │   │   ├── CheckerCountError
    │   │   └── SharedPointError
    │   ├── InvalidDiceError
    │   ├── InvalidMoveError
    │   ├── InvalidCubeError
    │   ├── InvalidVariantError
    │   ├── InvalidSettingsError
    │   └── InvalidStateError
    │       └── DicePhaseError
    └── UnknownVariantError(EngineError, LookupError)
    ```

  - BG-12 adds its command errors (for example an illegal command for the phase) under `EngineError`.
  - **Follows:** PY501, PY507, PY513. **Avoids:** PY509 (nothing here catches `Exception`).

- **C002-SIDE**: `side.py`, the `Side` enum.
  - Public interface: **A001-SIDE-OPPONENT**, `Side.opponent -> Side`.
  - Members `WHITE = "white"` and `BLACK = "black"`; the names are labels, not colours (Q001).
  - **Follows:** PY107. **Avoids:** Z108.

- **C003-POINTS**: `points.py`, point numbering shared by the board, the moves and the variants.
  - Public interface:
    - **A002-OPPOSITE**: `opposite(point: Point) -> Point` returns `25 - point` for points 1 to 24, and raises `InvalidPointError` otherwise (V024).
    - **A003-COUNTS-FROM**: `counts_from(placements: Mapping[int, int]) -> Counts` returns the 26-slot tuple with `placements[slot]` checkers in each listed slot and 0 elsewhere, and raises `InvalidPointError` for a key outside 0 to 25 (V025). Counts themselves are checked by `Board` and `Variant`.
  - Constants: `Point = NewType("Point", int)`, `OFF: Final = Point(0)`, `BAR: Final = Point(25)`, `SLOTS: Final = 26`, `POINTS: Final[tuple[Point, ...]]` (1 to 24), `type Counts = tuple[int, ...]`.
  - **Follows:** PY105, PY108, PY302. **Avoids:** Z108.

- **C004-DICE**: `dice.py`.
  - Public interface: `Dice(first, second)`; **A004-DICE-IS-DOUBLE**, `Dice.is_double -> bool`.
  - `type DieFace = Literal[1, 2, 3, 4, 5, 6]`; `DIE_FACES: Final[tuple[DieFace, ...]]`.
  - Errors: `InvalidDiceError` (V005).
  - **Follows:** PY107, PY301. **Avoids:** Z108.

- **C005-PLAY**: `play.py`.
  - Public interface: `CheckerMove(*, from_point, to_point, die, hit=False)`; `Play(moves=())`; `MAX_MOVES_PER_PLAY: Final = 4`.
  - Errors: `InvalidMoveError` (V006 to V012); checks follow L004.
  - **Follows:** PY301, PY319, PY127. **Avoids:** Z108 (a move is not a pair of integers or a notation string).

- **C006-CUBE**: `cube.py`.
  - Public interface: `Cube(*, value=1, owner=None)`; **A005-CUBE-IS-CENTRED**, `Cube.is_centred -> bool`; **A006-IS-VALID-CUBE-VALUE**, `is_valid_cube_value(value: int) -> bool` (a power of two, at least 1).
  - Errors: `InvalidCubeError` (V013). The maximum is a match setting and is checked by `MatchState` (V023).
  - **Follows:** PY301, PY110.

- **C007-VARIANTS**: `variants.py`, the registry.
  - Public interface: `VariantName = NewType("VariantName", str)`; `Variant(*, name, start_layout, checkers_per_side)`; `STANDARD: Final[Variant]`; `VARIANTS: Final[Mapping[VariantName, Variant]]` (a `MappingProxyType`); **A007-GET-VARIANT**, `get_variant(name: str) -> Variant`, which raises `UnknownVariantError`.
  - `start_layout` is one side's 26 counts, in its own numbering; both sides start from it. It is left out of the `repr`, which stays short.
  - Errors: `InvalidVariantError` (V014, V015).
  - **Follows:** Y231, Y105, PY105. **Avoids:** PZ201 (no registration at run time).

- **C008-BOARD**: `board.py`.
  - Public interface: `Board(*, white, black, variant=STANDARD)`; **A008-BOARD-COUNTS**, `Board.counts(side: Side) -> Counts`; **A009-STARTING-BOARD**, `starting_board(variant: Variant = STANDARD) -> Board`; **A010-FLIP**, `flip(board: Board) -> Board`; **A011-PIP-COUNT**, `pip_count(board: Board, side: Side) -> int`.
  - Key flows: L001-BOARD-VALIDATION, L002-FLIP, L003-PIP-COUNT.
  - Errors: `InvalidBoardError` and its subclasses (V001 to V004).
  - **Follows:** PY301, PY319, PY127, PY302, PY312. **Avoids:** PZ115 (the operations are functions, not methods), Z108.

- **C009-STATE**: `state.py`, match settings and the state of a game and of a match.
  - Public interface: `Phase` (enum); `Score(*, white=0, black=0)` with **A012-SCORE-OF**, `Score.of(side: Side) -> int`; `MatchSettings(*, length, crawford, jacoby, max_cube, variant=STANDARD)`; `GameState(*, board, turn, cube=Cube(), dice=None)`; `MatchState(*, settings, phase, score=Score(), game=None)`.
  - Errors: `InvalidSettingsError` (V016 to V019), `InvalidStateError` (V020, V022, V023), `DicePhaseError` (V021).
  - **Follows:** PY301, PY127, PY107 (the phase enum). **Avoids:** PZ115, Z202 (decider-only fields wait for BG-12).

- **C010-PUBLIC-API**: `__init__.py`.
  - Re-exports every public name with an explicit, sorted `__all__`, keeps `__version__`, and shows a doctest example in the package docstring.
  - Module graph, acyclic (Z101): `errors` and `side` import nothing from the engine; `points` imports `errors`; `dice` imports `errors`; `play` imports `dice`, `points` and `errors`; `cube` imports `side` and `errors`; `variants` imports `points` and `errors`; `board` imports `points`, `side`, `variants` and `errors`; `state` imports `board`, `cube`, `dice`, `side`, `variants` and `errors`.
  - **Follows:** PY201, PY202 (explicit imports). **Avoids:** Z101.

- **C011-TEST-SUPPORT**: `backend/engine/tests/conftest.py` and `backend/engine/tests/strategies.py`.
  - `conftest.py` registers the profiles and loads the one named by `HYPOTHESIS_PROFILE`, or `dev` when the variable is unset or empty; an unknown name fails loudly (Hypothesis raises `InvalidArgument`).
  - `strategies.py` holds the reusable strategies and helpers of T004, documented and typed (Y412). Slots are sampled points first, because Hypothesis favours the first entries of a sample.
  - Algorithm: L005-BOARD-GENERATION.

- **C012-TOOLING**: root `pyproject.toml` (pytest options), `Makefile` (`test-backend`), `.github/workflows/ci.yml` (backend job environment).

- **C013-KNOWLEDGE-DOCS**: `.knowledge/01-game-domain/index.md`, `.knowledge/01-game-domain/01-engine-vocabulary.md`, `.knowledge/index.md`, `docs/conf.py`, `docs/index.md`, plus the one-line updates to `.claude/rules/knowledge-docs.md`, `AGENTS.md` and `.knowledge/00-getting-started/03-daily-workflow.md`. The mirrored page has one H1, no skipped heading level, and no Markdown link outside its folder.

**Algorithms**

- **L001-BOARD-VALIDATION**: for each side, White then Black: (1) exactly `SLOTS` counts (V001); (2) no negative count (V002); (3) the counts add up to `variant.checkers_per_side` (V003). Then, for every point `p` from 1 to 24, White's count at `p` and Black's count at `opposite(p)` are not both positive (V004). Because the per-side checks run for both sides before the cross-side check, and the cross-side check is symmetric, a board and its flip always raise the same error type (E013).
- **L002-FLIP**: `replace(board, white=board.black, black=board.white)`. Validation runs again; a valid board's flip is valid because every invariant is symmetric.
- **L003-PIP-COUNT**: `sum(point * counts[point] for point in (*POINTS, BAR))` over the side's own counts. Slot 0 (borne off) contributes nothing.
- **L004-CHECKER-MOVE-VALIDATION**: (1) `0 < from_point <= 25` (V006); (2) `0 <= to_point < 25` (V007); (3) `to_point < from_point` (V008); (4) when `to_point` is 0, the distance is at most the die (V009) and the move does not hit (V010); otherwise the distance equals the die (V009).
- **L005-BOARD-GENERATION** (tests): draw a variant (standard, or a random test-only variant); spread its checkers over all 26 slots for one side; spread the other side's checkers over the slots left free (off, bar, and the points whose opposite the first side leaves empty); randomly decide which side is White. Every generated board is valid by construction.

## Data Model

- **M001-SIDE**: `Side(Enum)`: `WHITE = "white"`, `BLACK = "black"`; property `opponent`. Immutable by nature (enum).
- **M002-POINT-AND-COUNTS**: `Point` (`NewType` of `int`); `Counts` (`tuple[int, ...]`, 26 slots indexed by the owner's pip numbers: 0 = off, 1–24 = points, 25 = bar).
- **M003-DICE**: `Dice(first: DieFace, second: DieFace)`; positional, frozen, slotted.
  - **V005-DIE-FACE**: each die is from 1 to 6, checked at run time as well, for values that come from outside typed code.
- **M004-CHECKER-MOVE**: `CheckerMove(*, from_point: Point, to_point: Point, die: DieFace, hit: bool = False)`.
  - **V006-MOVE-FROM-RANGE**: `from_point` is a point (1 to 24) or the bar (25).
  - **V007-MOVE-TO-RANGE**: `to_point` is a point (1 to 24) or off (0).
  - **V008-MOVE-DIRECTION**: `to_point < from_point`: checkers move toward their own 0.
  - **V009-MOVE-DISTANCE**: the distance equals the die, except when bearing off, where it may be smaller (a higher die).
  - **V010-BEAR-OFF-NO-HIT**: a move to 0 cannot hit.
- **M005-PLAY**: `Play(moves: tuple[CheckerMove, ...] = ())`.
  - **V011-PLAY-SIZE**: at most `MAX_MOVES_PER_PLAY` (4) moves.
  - **V012-PLAY-DICE**: more than two moves only when every move uses the same die value.
- **M006-CUBE**: `Cube(*, value: int = 1, owner: Side | None = None)`.
  - **V013-CUBE-POWER-OF-TWO**: `value` is 1, 2, 4, 8 and so on.
- **M007-VARIANT**: `Variant(*, name: VariantName, start_layout: Counts, checkers_per_side: int)`.
  - **V014-VARIANT-CHECKERS**: `checkers_per_side` is at least 1.
  - **V015-VARIANT-LAYOUT**: `start_layout` has 26 non-negative counts adding up to `checkers_per_side`, and no point `p` has checkers in the layout at both `p` and `25 - p` (both sides start from the layout, so they would share that point).
- **M008-BOARD**: `Board(*, white: Counts, black: Counts, variant: Variant = STANDARD)`.
  - **V001-SLOT-COUNT**: each side has exactly 26 slots (`InvalidBoardError`).
  - **V002-NON-NEGATIVE**: no slot is negative (`NegativeCountError`).
  - **V003-CONSERVATION**: each side has exactly `variant.checkers_per_side` checkers, counting the bar and the borne-off checkers (`CheckerCountError`).
  - **V004-NO-SHARED-POINT**: for `p` in 1 to 24, `white[p]` and `black[25 - p]` are not both positive (`SharedPointError`).
- **M009-PHASE**: `Phase(Enum)`: `TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED`, `RESIGN_OFFERED`, `GAME_OVER`, `MATCH_OVER` (ADR-004), with lower-case string values.
- **M010-SCORE**: `Score(*, white: int = 0, black: int = 0)`.
  - **V020-SCORE-NON-NEGATIVE**: no score is negative (`InvalidStateError`).
- **M011-MATCH-SETTINGS**: `MatchSettings(*, length: int | None, crawford: bool, jacoby: bool, max_cube: int, variant: Variant = STANDARD)`.
  - **V016-SETTINGS-LENGTH**: `length` is `None` (money game) or at least 1.
  - **V017-CRAWFORD-MATCH-ONLY**: `crawford` is false in a money game.
  - **V018-JACOBY-MONEY-ONLY**: `jacoby` is false in a match.
  - **V019-MAX-CUBE**: `max_cube` is a valid cube value (a power of two, at least 1; 1 disables doubling).
- **M012-GAME-STATE**: `GameState(*, board: Board, turn: Side, cube: Cube = Cube(), dice: Dice | None = None)`; no invariant of its own (Q004).
- **M013-MATCH-STATE**: `MatchState(*, settings: MatchSettings, phase: Phase, score: Score = Score(), game: GameState | None = None)`.
  - **V021-DICE-IFF-AWAITING-PLAY**: the game has dice exactly when `phase` is `AWAITING_PLAY` (`DicePhaseError`); with no game there are no dice.
  - **V022-BOARD-VARIANT-MATCHES**: the game's board belongs to `settings.variant` (`InvalidStateError`).
  - **V023-CUBE-WITHIN-MAX**: the game's cube is at most `settings.max_cube` (`InvalidStateError`).
- **V024-OPPOSITE-RANGE**: `opposite` accepts points 1 to 24 only (`InvalidPointError`).
- **V025-PLACEMENT-KEYS**: `counts_from` accepts slots 0 to 25 only (`InvalidPointError`).
- **Immutability.** Every model is frozen and slotted (or an enum); fields are tuples, enums, ints, bools or other value objects; defaults that are value objects use `default_factory` or a module constant. **Follows:** PY301, PY319, PY312. **Avoids:** PZ214, PZ213, PZ202.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ERROR-HIERARCHY**: every exported error subclasses `EngineError`; the `Invalid*` errors are also `ValueError`s and `UnknownVariantError` is a `LookupError`; the board and dice-phase subclasses sit under their parents (validates F015).
- **U002-SIDE**: each side's opponent is the other one; the opponent of the opponent is the side itself; members parse from their values (F001).
- **U003-POINTS**: `opposite` on 1, 6, 13 and 24; `opposite(opposite(p)) == p` for every point; `OFF`, `BAR`, 26 and -1 raise; `counts_from` places checkers and rejects keys outside 0 to 25 (F002, E014, E016).
- **U004-DICE**: every pair of faces builds; 0, 7 and -1 raise for either die; `is_double` (F003).
- **U005-CHECKER-MOVE-VALID**: an ordinary move, a bar entry, an exact bear-off, a bear-off with a higher die and a hit all build (F004, E002, E003).
- **U006-CHECKER-MOVE-INVALID**: one parametrised case per rule V006 to V010 (F004).
- **U007-PLAY**: the empty play, one move, two moves with different dice, two to four moves of a double, and the rejections for five moves and for three moves with mixed dice (F005, E004, E005).
- **U008-CUBE**: the default cube is centred at 1; owned cubes; a centred cube at 2; values 0, -2, 3, 6, 12 and 48 raise; `is_valid_cube_value` (F006, E009).
- **U009-STANDARD-VARIANT**: the standard layout, 15 checkers, a pip count of 167 per side (F007).
- **U010-VARIANT-INVALID**: one case per part of V014 and V015, and a valid three-checker variant (F007, E006).
- **U011-REGISTRY**: the registry holds only `standard`, cannot be modified, and `get_variant` finds it or raises with the list of names (F007, S004, E015).
- **U012-BOARD-START**: `starting_board()` puts each side's checkers on its 24, 13, 8 and 6 points; `counts(side)` returns that side's tuple (F008, F009).
- **U013-BOARD-INVALID**: parametrised over both sides: 25 and 27 slots, a negative count on the off, a point or the bar, 0, 14 and 16 checkers, and a shared point at 1, 6, 12, 13 and 24 (F008, S003).
- **U014-BAR-AND-OFF-NOT-SHARED**: both sides on the bar, and both with borne-off checkers, build (E001).
- **U015-OTHER-VARIANT-BOARDS**: with a three-checker variant, a three-checker board builds and a fifteen-checker board raises (E006).
- **U016-FLIP-EXAMPLES**: the start position is its own flip; an asymmetric position swaps sides; flipping twice gives an equal board; the variant is kept (F010, S002).
- **U017-PIP-COUNT-EXAMPLES**: 167 at the start; a mid-game position with a checker on the bar; 0 when all are borne off; 25 × N when all are on the bar (F011, E007, E008).
- **U018-MATCH-SETTINGS**: valid matches (including length 1) and money games; each rule V016 to V019 rejects (F012, E012).
- **U019-SCORE**: defaults, `of(side)` and the negative-score rejection (F014).
- **U020-GAME-STATE**: defaults (a centred cube at 1, no dice) and fields (F013).
- **U021-DICE-PHASE**: every phase with and without dice, and without a game: only `AWAITING_PLAY` with dice, and every other phase without dice, build (F014, S003, E011).
- **U022-MATCH-STATE-CONSISTENCY**: a board from another variant and a cube above the maximum raise; a cube at the maximum builds (F014, E010).
- **U023-IMMUTABILITY**: an instance of every value object refuses attribute assignment (`FrozenInstanceError`) and has no instance `__dict__` (slots); enum members refuse assignment (S001, N002).
- **U024-PUBLIC-API-AND-PURITY**: the nine ticket types and the other public names import from the package root; `__all__` lists exactly the modules' public names (ruff's RUF022 keeps it sorted); the distribution declares no runtime dependency (F016, N001, S008).
- **U025-HYPOTHESIS-PROFILES**: `dev`, `ci` (2,000) and `nightly` (100,000) are registered; the active settings are those of the profile named by `HYPOTHESIS_PROFILE`, or `dev` when it is unset or empty (F017, S006).
- **U026-DOCTESTS**: every example in the engine's docstrings runs under pytest's doctest collection (N004).

**Property Test Scenarios** (Hypothesis, run at the active profile's size)

- **U027-PROP-CONSERVATION**: every generated board holds exactly its variant's checkers per side; moving one checker anywhere it may stand (possibly hitting a blot) keeps both totals and a valid board; adding or removing a single checker is always rejected with `CheckerCountError` (S007, V003).
- **U028-PROP-PIP-ARITHMETIC**: the pip count equals the sum of every checker's own number (the bar counts 25, off counts 0); it lies between 0 and 25 × N and is 0 exactly when every checker is off; moving a checker from `a` to `b` lowers the mover's count by `a - b`, and a hit on the mover's point `b` raises the opponent's by `b` (S007, F011).
- **U029-PROP-MIRROR-SYMMETRY**: `flip(flip(b)) == b`; `flip(b).counts(s) == b.counts(s.opponent)`; `pip_count(flip(b), s) == pip_count(b, s.opponent)`; the opponent's mirrored move on the flipped board gives the flipped result; a perturbed pair of counts builds or fails with the same error type in both orders (S002, S007, E013).

**Integration Test Scenarios**

The ticket asks for no integration tests in code. These runs check that the pieces fit together:

- **I001-BACKEND-GATES**: `make test-backend` passes with both coverage gates, and `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine` passes (S006, S008).
- **I002-DOCS-BUILD**: `make docs` builds the mirrored chapter and the API reference of the new modules with warnings as errors (S009).
- **I003-FULL-CHECK**: `make check` and `uv run pre-commit run --files <changed files>` pass (S008).

**Test Data Requirements**

- **T001-STANDARD-START**: `starting_board()` and its known counts and pip counts.
- **T002-HAND-BUILT-POSITIONS**: positions written with `counts_from`, such as a mid-game position where White has just been hit (one checker on the bar, a blot on its 5-point; pip counts 160 for White and 166 for Black), positions with all checkers off or on the bar, and the shared-point cases.
- **T003-THREE-CHECKER-VARIANT**: a test-only `Variant` with one checker on each of the 24, 23 and 22 points, never registered.
- **T004-STRATEGIES**: `sides`, `slots`, `variants()`, `boards()`, `perturbed_counts()` and `relocations()`, with the helpers `spread`, `with_counts` and `relocate`, in `backend/engine/tests/strategies.py`.

## Risk Assessment

- **R001-TYPE-LOCK-IN**: later tickets may want different shapes. Impact medium, probability medium. Mitigation: keep fields to what the ticket and ADRs need, record every choice as a Q### entry, and use keyword-only fields with defaults so BG-12 can add fields without breaking callers (C009, Q004).
- **R002-VALIDATION-IN-HOT-PATHS**: `__post_init__` runs for every board, which costs time in move generation. Impact medium for BG-9, probability high. Mitigation: BG-9 searches on mutable scratch arrays and builds `Board`s only at leaves (as its ticket says); profile before optimising (PY601) (C008).
- **R003-TEST-HELPER-IMPORTS**: under `--import-mode=importlib`, tests cannot import a sibling module by default. Impact low, probability certain. Mitigation: a `pythonpath` entry for `backend/engine/tests`, checked in a scratch run before the spec was written (Q012).
- **R004-CI-RUNTIME**: 2,000 examples per property could slow CI. Impact low, probability low. Mitigation: cheap strategies (L005) and no deadline in CI; measure the `ci` run in the plan's checkpoints (N006).
- **R005-DOCS-BUILD**: sphinx-autoapi could choke on PEP 695 aliases or re-exports. Impact medium, probability low. Mitigation: a scratch build with the same autoapi options rendered `type` aliases, `NewType`s and re-exports without warnings; `make docs` runs at the end (C013).
- **R006-COVERAGE-GATE-SCOPE**: the second report must look at the engine only. Impact low. Mitigation: `--include='*/backgammon_engine/*'`, so future packages keep the 90% gate (Q014).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so the following tickets can rely on them.

### Q001-SIDE-REPRESENTATION
**Question:** The ticket lists `Side` among the frozen, slotted dataclasses. Should it be a dataclass, and what are its members called?

**Decision:** `Side` is an `Enum` with `WHITE = "white"` and `BLACK = "black"`, and an `opponent` property.

**Rationale:** a side is a closed set of two values (PY107); an enum is immutable, hashable and comparable by identity, which is what the ticket's "frozen" asks for, while a dataclass would allow any number of instances. White and Black are the traditional labels in backgammon literature; they are labels only, since themes choose the checker colours. String values read well in logs and parse from the wire (`Side("white")`).

**Impact:** the AC's immutability test treats `Side` as an enum; every other ticket type is a dataclass.

### Q002-BOARD-FRAME
**Question:** Should the board's two arrays be "the player and the opponent" (relative, as inside GNU Backgammon) or "White and Black" (absolute), and how does code read one side?

**Decision:** absolute. `Board` has a `white` and a `black` field, each in that side's own pip numbers, and `board.counts(side)` returns one of them. Code that works for one side takes a `Side` argument. `flip` swaps the two arrays.

**Rationale:** a stored position then never changes meaning when the turn passes, so the decider (BG-12) never flips boards, and the codecs and the renderer get a fixed frame. Each array is still in its owner's numbering, so move generation for any side reads `counts(side)` and `counts(side.opponent)` and translates with `opposite`, with no flipping. The swap is still the perspective flip of the ticket: the flipped board is the board as the other player sees it, which is what the mirror-symmetry properties use (BG-9: a position and its mirror have mirrored plays).

**Impact:** BG-8 and BG-9 generate plays for an explicit side; BG-11 encodes the side on roll first; the knowledge page explains the frame with a numbering diagram.

### Q003-WHERE-CONSERVATION-IS-CHECKED
**Question:** Conservation depends on the variant. Should the board know its variant, or should only the match state check the total?

**Decision:** `Board` has a `variant` field, defaulting to `STANDARD`, and checks the exact total itself. `MatchState` checks that the game's board belongs to the settings' variant.

**Rationale:** every `Board` anywhere in the system is then a complete, conserved position, which catches a lost or duplicated checker in move generation at the first board built (PY127). Keeping only "both sides have the same number of checkers" on the board would miss a checker lost by each side, and would leave conservation to callers. A full `Variant` rather than a bare `checkers_per_side` keeps the context meaningful and the repr readable. The dependency stays one-way (`board` imports `variants`).

**Impact:** a decoder (BG-11) and a fixture loader (BG-8) pass the variant when it is not standard; boards from different variants are never equal.

### Q004-PHASE-AND-STATE-SPLIT
**Question:** Where do the phase and the dice live, and how much of BG-12's state should exist now?

**Decision:** `MatchState` holds `settings`, `phase`, `score` and an optional `game`; `GameState` holds `board`, `turn`, `cube` and `dice`. `MatchState` checks the dice-phase invariant (V021). `game` is `None` before the first game. Fields that only the decider needs (seats, the resignation level, Crawford flags, the game number) are left to BG-12.

**Rationale:** ADR-004 says a match is always in one phase, and the transition table is keyed by it, so the phase belongs to the match. `MATCH_OVER` would make no sense as a phase of a game. Keeping the dice with the game keeps everything an AI needs to choose a play in one value. Adding speculative fields now would guess BG-12's design (Z202); keyword-only dataclasses let BG-12 add fields with defaults without breaking callers.

**Impact:** `GameState` has no validation of its own; the "dice while no play is awaited" test builds a `MatchState`.

### Q005-CUBE-RULES
**Question:** Beyond "a power of two", should the cube enforce "centred exactly when the value is 1", and an upper bound?

**Decision:** no. `Cube` checks only that the value is a power of two of at least 1. The upper bound is `MatchSettings.max_cube`, checked by `MatchState`.

**Rationale:** GNU Backgammon represents a centred cube above 1 (automatic doubles), and its Match ID stores value and owner independently, so BG-11 must be able to round-trip such states. The maximum is a match setting, not a property of the cube.

**Impact:** `Cube(value=2)` is valid; BG-12 decides whether its commands can produce it.

### Q006-MATCH-SETTINGS-FIELDS
**Question:** Which settings get defaults, and which combinations are invalid?

**Decision:** the fields are keyword-only and required, except `variant`, which defaults to `STANDARD`. `max_cube` has no default here. A money game (`length=None`) cannot use the Crawford rule; a match cannot use the Jacoby rule; `max_cube` is a power of two of at least 1 (1 disables doubling).

**Rationale:** the default maximum cube is PRD OQ-13, which belongs to BG-12. A default of `crawford=False` would silently drop a standard rule from matches, and a default of `True` would make every money game invalid, so both are explicit. Rejecting rules that cannot apply keeps invalid settings out of `MatchCreated` events.

**Impact:** callers always state the length, Crawford, Jacoby and the maximum cube; BG-12 may add a factory with the OQ-13 default.

### Q007-DICE-ORDER-AND-TYPES
**Question:** Should `Dice` be ordered canonically, and how are faces typed?

**Decision:** dice keep the order rolled. Faces are `DieFace = Literal[1, 2, 3, 4, 5, 6]`, also checked at run time.

**Rationale:** normalising in `__post_init__` would need `object.__setattr__` on a frozen dataclass (PZ213), and requiring callers to sort is error-prone; the interface may also want to show the dice as rolled. The `Literal` lets mypy reject `Dice(0, 7)` in typed code, and the run-time check covers values from outside it.

**Impact:** `Dice(3, 5) != Dice(5, 3)`; code that compares rolls as sets (movegen) works with the values, not the object.

### Q008-CHECKER-MOVE-FIELDS
**Question:** What does a checker move record, and what can it check without a board?

**Decision:** `from_point`, `to_point`, `die` and `hit` (default `False`), in the mover's own numbering. It checks the ranges, the direction, the distance against the die (with the bear-off exception) and that bearing off never hits.

**Rationale:** these are the four fields ADR-003 gives to a graph edge, so BG-10 can reuse the type; the die is needed because a bear-off with a higher die cannot be derived from the two points. The flag lets notation and animations show hits without replaying the rules. Everything else depends on the board and belongs to move generation.

**Impact:** BG-8 sets `hit`; a play's moves stay in the order played.

### Q009-ERROR-HIERARCHY
**Question:** How fine-grained is the hierarchy, and should it mix in built-in exceptions?

**Decision:** one root, `EngineError`. Errors raised while building a value inherit `InvalidValueError`, which is also a `ValueError`; a failed registry lookup is an `UnknownVariantError`, which is also a `LookupError`. Each value object has its own class, and the four invariants of the acceptance criteria have dedicated subclasses (`NegativeCountError`, `CheckerCountError`, `SharedPointError`, `DicePhaseError`).

**Rationale:** callers can catch everything from the engine at once, or one kind precisely; tests can assert the exact violation. Mixing in `ValueError` lets the Pydantic models of BG-19 report engine validation as ordinary validation errors.

**Impact:** BG-12 adds its command errors under `EngineError`.

### Q010-MODULE-LAYOUT
**Question:** The ticket names `board`, `dice`, `cube`, `play`, `variants` and an exception module. Where do `Side`, point numbering, the phase and the state types go?

**Decision:** `side.py` (`Side`), `points.py` (point numbering shared by moves, variants and the board), `errors.py` (the hierarchy) and `state.py` (`Phase`, `Score`, `MatchSettings`, `GameState`, `MatchState`).

**Rationale:** `variants` and `board` both need the numbering and the count layout, and `board` imports `variants`; putting the numbering in its own module keeps the import graph acyclic (Z101) without `TYPE_CHECKING` tricks. Match settings live with the state that validates against them.

**Impact:** BG-12's `match/` package imports the state types from `backgammon_engine.state`.

### Q011-HYPOTHESIS-PROFILES
**Question:** What are the profiles called, and what do they change besides the number of examples?

**Decision:** `dev` (100 examples, Hypothesis's default deadline) is the default; `ci` has 2,000 examples, no deadline and `print_blob=True`; `nightly` has 100,000 examples, no deadline and `print_blob=True`. The `HYPOTHESIS_PROFILE` environment variable selects one; an unset or empty variable means `dev`, and an unknown name fails.

**Rationale:** shared CI runners have unpredictable timing, so deadlines there would only add flaky failures; `print_blob` lets a failure found in CI be replayed locally with `@reproduce_failure`. Runs stay random rather than derandomised, so each run explores new examples.

**Impact:** BG-18's nightly workflow only sets `HYPOTHESIS_PROFILE=nightly`.

### Q012-TEST-HELPER-IMPORTS
**Question:** With `--import-mode=importlib`, how do test modules import the shared strategies?

**Decision:** add `pythonpath = ["backend/engine/tests"]` to the pytest configuration and import `strategies` as a top-level module.

**Rationale:** importlib mode does not put test folders on `sys.path`. Turning `tests/` into a package would name it `tests`, which will collide with the other workspace packages' `tests/` folders; strategies cannot live in the engine itself, which has no Hypothesis dependency. The `pythonpath` entry is explicit, and mypy and ruff already resolve the module from the tests folder.

**Impact:** a later package that needs its own helpers gives them a distinct module name.

### Q013-DOCTESTS
**Question:** Docstring examples (PY405) can rot. How are they kept honest?

**Decision:** add `--doctest-modules` to the pytest options.

**Rationale:** it runs every `>>>` example under the same command and coverage as the tests (Y413), with one line of configuration instead of a hand-written runner.

**Impact:** docstring examples across the backend must run; an example that cannot run uses a plain code block instead.

### Q014-COVERAGE-GATE
**Question:** How does `make test-backend` enforce 100% branch coverage for the engine and 90% overall?

**Decision:** keep `uv run pytest --cov --cov-report=term-missing` (the 90% gate from `[tool.coverage.report]`) and add `uv run coverage report --include='*/backgammon_engine/*' --fail-under=100`.

**Rationale:** coverage cannot apply two thresholds in one report; a second report over the same data file is the smallest change and leaves the overall gate as it is.

**Impact:** the command CI runs is unchanged (`make test-backend`); a future package can be gated the same way.

### Q015-VARIANT-NAMES-AND-REGISTRY
**Question:** How are variants named and registered?

**Decision:** names are `VariantName`, a `NewType` of `str`. `VARIANTS` is a `MappingProxyType` built once in `variants.py`, with no registration function; `get_variant` accepts any string.

**Rationale:** the set of variants is open-ended data, so a `Literal` would have to change with each variant; a read-only mapping avoids mutable global state (PZ201), and adding a variant is one more entry, not a change to the rules code (FR-112, Y105).

**Impact:** registering Nackgammon or Hypergammon later is a data change plus tests.

### Q016-COVERAGE-REPORTING-COMMAND
**Question:** The acceptance criteria say that `uv run pytest backend/engine` reports 100% branch coverage, but pytest only measures coverage with `--cov`. Should coverage be switched on by default?

**Decision:** no. Coverage stays opt-in: `make test-backend` (the command CI runs) and `uv run pytest backend/engine --cov` report it, and the criterion is read as "pytest with coverage over the engine".

**Rationale:** with `--cov` in the default options, the 90% threshold in `[tool.coverage.report]` would fail every run of a single test file, which is how the test-first loop works (Y415). The Makefile is the single entry point for checks, and it already applies both gates.

**Impact:** the docs and the plan quote `make test-backend` or `--cov` whenever they mention coverage.
