# Spec: Reference move generator and golden positions

**File:** `.knowledge/artifacts/tickets/BG-8/spec.md`
**Task ID:** BG-8
**Created:** 2026-12-23
**Status:** Implemented

---

## Overview

- **Summary.** Write the reference move generator of `backgammon_engine`: a slow, obviously correct oracle that returns every legal play of a roll, one play per final position. Pin it with about 60 golden positions whose legal plays were worked out by hand, stored as JSON in `contracts/fixtures/` so that pytest now, and Vitest later, read the same file. Add the GNU Backgammon position key that deduplicates plays, and the Hypothesis properties the ticket asks for.
- **Problem.** Legal moves are the subtlest rules of the game: bar entry first, as many dice as possible in either order, the higher die, doubles, three bear-off rules, and the hit that suspends bearing off. The fast generator (BG-9) and the legal-move graph (BG-10) need a yardstick that is right by construction, and that yardstick needs its own independent check: positions verified by a person.
- **Goals.**
  - An oracle written for clarity over speed (PY600), small enough to read top to bottom, fast enough for thousands of property examples.
  - Hand-verified goldens covering every rule, in a documented, versioned format that the frontend's board-fixture parser (BG-14) already accepts.
  - Properties for soundness, completeness, maximal dice, the higher die, bar first, conservation, pip arithmetic and symmetry (Y414).
  - A rules page in the game-domain chapter that lists every rule with its goldens.

## Success Criteria

- **S001-REFERENCE-GENERATOR**: `backgammon_engine.movegen` provides `reference_plays(board, side, dice)`, which returns the legal plays of a roll, applying bar entry first, the maximum number of dice, the higher die when only one die can be used, four moves for doubles, bear-off by the exact die or by a higher die from the highest occupied point, and the hit that suspends bearing off (AC 1).
- **S002-DEDUPLICATED-BY-KEY**: plays that reach the same final position are merged by the GNU Backgammon position key, `position_key(board, side)`; each remaining play is a canonical representative (AC 2).
- **S003-GOLDENS-PASS**: 61 hand-verified golden positions, each with its full set of legal plays, pass against the oracle; together they cover every rule, rolls with no move and forced moves (AC 3).
- **S004-SHARED-FIXTURES**: the goldens live in `contracts/fixtures/golden-positions.json`, in board fixture format version 1 (the format of BG-14), extended with optional fields; `contracts/README.md` documents it (AC 4).
- **S005-PROPERTIES-PASS**: Hypothesis properties pass: every play uses the maximal number of dice; the higher-die rule; bar first; plus soundness, completeness, conservation, pip arithmetic, distinct positions, mirror symmetry and dice-order independence (AC 5).
- **S006-COVERAGE-AND-PURITY**: `make test-backend` keeps the engine at 100% branch coverage, and the engine still has no runtime dependency and does no I/O (AC 6).
- **S007-DOCUMENTED**: reST docstrings with runnable examples on every public module, class and function; `.knowledge/01-game-domain/02-move-rules.md` lists every rule with the goldens that pin it; `make docs` passes (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-LEGAL-MOVES**: `legal_moves(board, side, die)` returns every checker move `side` may make with one die, ignoring the rest of the roll: only entering moves while it has a checker on the bar; no landing on a point held by two or more opposing checkers; a hit when landing on a single opposing checker; bearing off only when every checker is in the home board, with the exact die, or with a higher die from the highest occupied point. Moves come from the highest starting point down.
- **F002-APPLY-MOVE**: `apply_move(board, side, move)` returns the board after `side` plays one checker move; a hit sends the opposing checker to its bar. It raises `IllegalMoveError` when the move is not one of `legal_moves(board, side, move.die)`, naming the moves that are.
- **F003-APPLY-PLAY**: `apply_play(board, side, play)` applies the moves of a play in order, each through `apply_move`. The empty play returns the board unchanged. Whether the play suits a roll is the generator's question, not this function's.
- **F004-REFERENCE-PLAYS**: `reference_plays(board, side, dice)` returns the legal plays, never empty (a roll with no move gives the empty play), following L001.
- **F005-MAXIMUM-DICE**: only plays that use as many dice as possible are legal, trying both orders of a non-double; a play that bears off the side's last checker counts as using every die (Q005).
- **F006-HIGHER-DIE**: when only one die of a non-double can be used, only plays with the higher die are legal, if there are any; otherwise those with the lower die.
- **F007-DEDUPLICATION**: plays with the same final position, compared by `position_key`, are one play. The canonical representative is the greatest move sequence under L002, and the plays come sorted by the same order, greatest first (Q004).
- **F008-POSITION-KEY**: `position_key(board, side)` returns GNU Backgammon's 80-bit position key of `board` with `side` on roll, as `PositionKey`, a `NewType` of `bytes` (Q006).
- **F009-ILLEGAL-MOVE-ERROR**: `errors.py` gains `IllegalMoveError(EngineError, ValueError)`: a checker move or a play that breaks the rules in the position it is played in (Q007).
- **F010-PUBLIC-API**: `backgammon_engine.movegen` and `backgammon_engine` re-export the new public names, each module declaring its own `__all__` (PY201).
- **F011-GOLDEN-FILE**: `contracts/fixtures/golden-positions.json` holds the goldens in board fixture format version 1 (M005), with a top-level rule vocabulary and, per fixture, the rules it pins and its plays.
- **F012-GOLDEN-LOADER**: `backend/engine/tests/goldens.py` reads the file, checks its shape and returns typed goldens with their `Board`, side, `Dice` and plays.
- **F013-GOLDEN-SUITE**: `backend/engine/tests/test_goldens.py` checks, for every golden and every generator in its list (today the oracle; BG-9 adds the fast one), that the final positions of the generated plays are exactly those of the expected plays.
- **F014-CONTRACTS-README**: `contracts/README.md` describes the folder, the format, its versioning and how to add a golden.
- **F015-RULES-PAGE**: `.knowledge/01-game-domain/02-move-rules.md` explains each rule, lists its goldens, and describes the oracle, the canonical play and the position key; the chapter and master indexes list it.

**Non-Functional Requirements**

- **N001-PURITY**: the engine imports only the standard library and does no I/O (ADR-002); the fixture file is read by the tests, never by the engine. `lint-imports` and `deptry` stay green.
- **N002-CLARITY-OVER-SPEED**: the oracle follows the rules as they are written: one function per rule, no bit tricks, no mutable state escaping a function (PY600, PZ206). The only optimisation is merging transpositions, which does not change the result (Q003).
- **N003-SPEED-FOR-PROPERTIES**: on generated positions the oracle takes about 1 ms on average and stays well under Hypothesis's 200 ms deadline in the worst case seen. At the `ci` profile the twelve new properties take about 35 s without coverage, and about a minute under coverage, as `make test-backend` runs them in CI (R002).
- **N004-IMMUTABILITY-AND-TYPES**: value objects stay frozen and slotted (PY301); results are tuples (PY319); mypy `--strict` passes with no `Any` (PY109, PY118); `PositionKey` is a `NewType` (PY105).
- **N005-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), imperative summary lines, runnable examples executed as doctests (PY405, Y413).
- **N006-ACTIONABLE-ERRORS**: `IllegalMoveError` names the side, the move and the legal moves for that die (PY513).
- **N007-COVERAGE**: the engine stays at 100% branch coverage (Y416).
- **N008-FIXTURE-STABILITY**: the fixture format is fixed here and changes only together with the behaviour it pins down (`.claude/rules/contracts.md`); new fields are optional.

**Dependencies**

- **D001-BG-7-VALUE-OBJECTS**: `Board`, `Side`, `Dice`, `CheckerMove`, `Play`, `Variant`, point numbering, the error hierarchy, the Hypothesis profiles and the shared strategies (PR #11, which this branch is stacked on).
- **D002-BG-14-FIXTURE-FORMAT**: board fixture format version 1 and its parser (`ft/BG-14-board-geometry`), which ignores unknown fields; the goldens keep its header and fields.
- **D003-NO-NEW-TOOLS**: Hypothesis and pytest are already in the `dev` group; nothing is installed. GNU Backgammon is not installed: a cross-check with it needs the owner's approval (ticket, manual testing).
- **D004-DOWNSTREAM**: BG-9 runs the golden suite and differential properties against the oracle; BG-10 builds its leaves with the same key and canonical play; BG-11 builds the Position ID on `position_key`; BG-12 applies recorded plays with `apply_play`.

**Edge Cases**

- **E001-NO-MOVE**: a roll that allows no move gives exactly one play, the empty play.
- **E002-DANCE**: no checker on the bar can enter: the empty play, even when other checkers could move.
- **E003-PARTIAL-ENTRY**: two checkers on the bar and one die enters: one entering move and nothing else.
- **E004-LAST-CHECKER-WITH-DICE-LEFT**: bearing off the last checker with one die of a non-double, or with two moves of a double, is legal and ends the play.
- **E005-SAME-POSITION-EITHER-DIE**: a lone checker on the 2-point with 6-5 bears off with either die; this is one play, represented with the 6.
- **E006-ARRIVING-HOME-THIS-TURN**: a checker that enters the home board with the first die lets another (or the same) checker bear off with the second.
- **E007-HIT-WHILE-BEARING-OFF**: a side with a checker on the bar may not bear off, even after entering it, until that checker is home.
- **E008-PARTIAL-DOUBLES**: a double that can be played only one, two or three times gives plays of that many moves.
- **E009-SAME-POINTS-DIFFERENT-HITS**: plays that leave the mover's checkers on the same points but hit different blots are different plays.
- **E010-ONE-ORDER-ONLY**: a checker that uses both dice needs an open landing point after the first die; when one order is blocked, the play exists only in the other.
- **E011-EVERY-CHECKER-OFF**: a side with every checker already borne off has only the empty play.
- **E012-OTHER-VARIANTS**: test-only variants with 1 to 15 checkers a side follow the same rules; "every checker" means the variant's count.
- **E013-BLACK-TO-MOVE**: plays are written in the mover's own numbering, so Black's opening plays equal White's.
- **E014-WRONG-HIT-FLAG**: `apply_move` refuses a move whose `hit` flag disagrees with the board.
- **E015-BOTH-ORDERS-BLOCKED**: a checker whose two landing points after the first die are both blocked cannot use both dice.

**Out of Scope**

- The fast generator, make and unmake, the differential tests and the benchmark (BG-9).
- The legal-move graph and its fixtures (BG-10).
- Position ID and Match ID strings, and the Position IDs in the fixtures (BG-11).
- Whether a play suits the current roll inside a match, turn passing and scoring (BG-12).
- Move notation such as `13/7*` as a public format (BG-19); the error messages use it informally.
- A GNU Backgammon cross-check of the goldens, which needs the owner's approval to install it.
- Switching the frontend's fixture loader to the goldens (a BG-14 follow-up; Q008 explains how).

## Technical Approach

- **Strategy.** Test-first (Y415), from the bottom up: the error class, the position key, single checker moves, applying moves, whole plays, the public API, the properties, then the goldens and the docs. Unit tests pin each rule in isolation with parametrised cases (Y404); the goldens pin whole positions (Y407); the properties check the rules over generated positions (Y414).
- **One reference module.** `movegen/reference.py` holds the whole oracle, so a reviewer reads the rules top to bottom: what one checker may do, how a move changes the board, every way to play a roll, the dice rules, and the merge into canonical plays (Q001).
- **A light internal position.** The search works on a private frozen pair of count tuples, seen from the side to move, and builds a validated `Board` only for each finished branch. Every final position therefore passes the board's invariants (conservation, no shared point) at run time.
- **Technology.** Standard library only (`dataclasses`, `typing`); `json` and `pathlib` only in the tests.
- **Integration points.**
  - `errors.py` and the package `__init__.py`: one new error and the new public names.
  - `contracts/`: the new shared folder, with its README and the golden file.
  - `backend/engine/tests/`: new test modules and helpers; `strategies.py` gains position and dice strategies.
  - `.knowledge/01-game-domain/`: the rules page, mirrored into the docs site by `docs/conf.py` with no configuration change.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (a pure engine: no dependency, no I/O)
- `ADR-003 - Server-authoritative legal-move graph` (the rules, leaves deduplicated by the GNU Backgammon position key, one canonical play per leaf)
- `ADR-006 - Contract code generation` (shared golden fixtures in `contracts/fixtures/`, read by pytest and Vitest)
- No new ADR: the decisions below are local to move generation and the fixture format, and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: the key in its own module; the oracle's rules in one cohesive module.
  - Y404-PARAMETRIZE, Y407-TEST-DATA, Y414-PROPERTY-TESTING, Y415-TDD, Y412-TEST-HELPERS, Y413-DOCTEST, Y406-INTEGRATION-TESTS (the golden suite), Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z108-PRIMITIVE-OBSESSION: moves and plays are `CheckerMove` and `Play`, keys are `PositionKey`.
  - Z203-MISSING-ABSTRACTION: one position key shared with BG-11; one single-move rule used by the public API and the search.
  - Z202-PREMATURE-ABSTRACTION and Z113-SPECULATIVE-GENERALITY: no generator class or protocol before BG-9 needs one; the golden suite simply lists its generators.
  - Z304-MISSING-EDGE-CASES: E001 to E015, each with a golden or a unit test.
  - Z305-SLOW-TESTS: the transposition merge and cheap strategies keep the properties fast.
  - Z308-TEST-CODE-IN-PRODUCTION: the fixture loader and the builders live in the tests folder.
- **Python:**
  - PY600-PREMATURE-OPTIMIZATION: clarity first; the one optimisation was measured (Q003).
  - PY301-FROZEN-DATACLASSES, PY319-IMMUTABLE-COLLECTIONS: the private position and branch types, the returned tuples.
  - PY302-PURE-FUNCTIONS: every public function; scratch dictionaries never leave the function that builds them (PZ206).
  - PY105-NEWTYPE: `PositionKey`. PY108-FINAL: the constants.
  - PY501-EXCEPTION-HIERARCHY, PY507-CUSTOM-EXCEPTIONS, PY513-ERROR-MESSAGES: `IllegalMoveError`.
  - PY201-PUBLIC-API: `__all__` everywhere. PY400 to PY405: docstrings.
- **Python anti-patterns avoided:** PZ115-DATACLASS-WITH-BEHAVIOR (the private dataclasses hold data only), PZ200-MUTATING-ARGUMENTS, PZ206-MUTABLE-RETURN-INTERNAL, PZ109-MUTABLE-DEFAULTS.

## Detailed Component Design

- **C001-ILLEGAL-MOVE-ERROR**: `errors.py`.
  - `IllegalMoveError(EngineError, ValueError)`: "a checker move or a play breaks the rules in the position it is played in". It is a sibling of `InvalidValueError`, whose errors concern values that are impossible whatever the position.
  - **Follows:** PY501, PY507. **Avoids:** PY509.

- **C002-POSITION-KEY**: `keys.py`.
  - Public interface: `PositionKey = NewType("PositionKey", bytes)`; **A001-POSITION-KEY**, `position_key(board: Board, side: Side) -> PositionKey`.
  - Algorithm L003. The key is shared with BG-11's Position ID (Z203).
  - **Follows:** PY105, PY302, PY108. **Avoids:** Z108.

- **C003-REFERENCE-GENERATOR**: `movegen/reference.py`, the oracle.
  - Public interface:
    - **A002-LEGAL-MOVES**: `legal_moves(board: Board, side: Side, die: DieFace) -> tuple[CheckerMove, ...]`.
    - **A003-APPLY-MOVE**: `apply_move(board: Board, side: Side, move: CheckerMove) -> Board`, raising `IllegalMoveError`.
    - **A004-APPLY-PLAY**: `apply_play(board: Board, side: Side, play: Play) -> Board`, raising `IllegalMoveError`.
    - **A005-REFERENCE-PLAYS**: `reference_plays(board: Board, side: Side, dice: Dice) -> tuple[Play, ...]`.
  - Internal data: M001 (`_Position`), M002 (`_Branch`).
  - Algorithms: L001 (the oracle), L002 (the canonical order), L004 (one checker move), L005 (applying a move).
  - Errors: `IllegalMoveError` from `apply_move` and `apply_play`, with the side, the move and the legal moves for its die. Everything else is validated by the value objects already.
  - **Follows:** PY600, PY302, PY301, PY319, Y107. **Avoids:** PZ115, PZ200, PZ206.

- **C004-MOVEGEN-PACKAGE**: `movegen/__init__.py` re-exports A002 to A005 with an explicit `__all__`, and its docstring introduces the package and what BG-9 and BG-10 will add.

- **C005-PUBLIC-API**: `backgammon_engine/__init__.py` re-exports `IllegalMoveError`, `PositionKey`, `position_key`, `legal_moves`, `apply_move`, `apply_play` and `reference_plays` in its sorted `__all__`. Module graph, still acyclic (Z101): `keys` imports `board`, `points` and `side`; `movegen.reference` imports `board`, `dice`, `errors`, `keys`, `play`, `points`, `side` and `variants`.

- **C006-GOLDEN-FILE**: `contracts/fixtures/golden-positions.json` (M005, M006) and `contracts/README.md` (F014).

- **C007-TEST-SUPPORT**:
  - `backend/engine/tests/goldens.py`: the loader (F012), with `Golden`, `GoldenFile`, `load_golden_file()` and `final_position()`; it resolves the file from the repository root.
  - `backend/engine/tests/builders.py`: `position()` builds a board from the mover's point of view (unplaced checkers are borne off) and `notation()` writes a play as text, such as `13/7* 8/7` or `2/off(6)`.
  - `backend/engine/tests/strategies.py`: `positions()` (a board and the side to move, shaped to reach every rule, L006), `one_die_positions()` (a runner position and a roll that allows one die at most), `with_rolls()`, `dice_rolls` and `non_double_rolls`.

- **C008-RULES-PAGE**: `.knowledge/01-game-domain/02-move-rules.md`, the chapter index and the master index; a pointer from `01-engine-vocabulary.md`; the M1 and M2 rows of the repository tour mention `contracts/fixtures/`.

**Algorithms**

- **L001-REFERENCE-PLAYS**:
  1. Take the position from the mover's side (M001).
  2. List the orders in which the dice may be played: `(a, b)` and `(b, a)` for a non-double, `(d, d, d, d)` for a double.
  3. For each order, play the dice one at a time, in every way `legal_moves` allows (L004, L005). A branch ends when the dice run out, or when the next die has no legal move. Two partial branches of the same order that reach the same position with the same dice still to play can continue in exactly the same ways, so the search keeps one of them, the greater under L002 (Q003).
  4. Count the dice each finished branch uses: the number of its moves, or every die of the roll when it bore off the side's last checker (Q005). Keep the branches that use the most.
  5. If the roll is not a double and the most is one die, keep the branches whose move uses the higher die, if there are any.
  6. Build each kept branch's final `Board` (validated), group the branches by `position_key(final, side)`, keep the greatest sequence of each group (L002), and return them as `Play`s, greatest first.
- **L002-CANONICAL-ORDER**: move sequences compare lexicographically, each move by `(from_point, die)`. The greatest sequence plays the checker furthest from home first and, between two moves from one point, the higher die first. Within one search, a move's starting point and die fix its end point and its hit flag, so the order is total on distinct branches.
- **L003-POSITION-KEY**: build a bit string. For the side not on roll, then the side on roll, and for each of its slots 1 to 24 and then the bar (25), append as many 1 bits as it has checkers there, then a 0 bit. Borne-off checkers are implied by the variant's total. Pack the bits little-endian, bit `i` into bit `i % 8` of byte `i // 8`, into `ceil((2 × checkers_per_side + 50) / 8)` bytes: 10 for standard backgammon, as in GNU Backgammon.
- **L004-ONE-CHECKER-MOVE**: with a checker on the bar, the only candidate is the bar itself; otherwise every point holding a checker, from 24 down. From a candidate `s`, the die `d` leads to `t = s - d`:
  - if `t ≥ 1`, the move is legal unless the opponent has two or more checkers on `t` (its point `25 - t`); with exactly one, the move hits;
  - otherwise the checker would bear off: legal only when no checker of the side is on points 7 to 24 or the bar, and either `d = s` (the exact die) or no checker stands on a point above `s` (a higher die from the highest occupied point).
- **L005-APPLY-MOVE**: take a checker off `from_point` and put it on `to_point` (slot 0 when bearing off); when the move hits, the opposing checker on that point goes to its own bar.
- **L006-POSITION-GENERATION** (tests): draw a variant (standard or a test-only one) and how many of the mover's checkers are on its bar (none most of the time, else one or two). Then either stack the mover's other checkers on up to eight slots of an area (anywhere; the home board and the tray; points 1 to 9 and the tray), or make a runner position: one free checker on any point, the others on the ace point or in the tray. Stack the opponent's checkers on up to twelve of the free slots (in front of the runner, if there is one), its bar and its tray; draw which side moves. Every board is valid by construction, and bar, bear-off, blocking and one-die positions are frequent. For the maximal-dice and higher-die properties, `one_die_positions()` adds runner positions built so that the roll allows one die at most: the runner stands on point 13 or higher, and the opponent closes the point that both dice reach and, half of the time each, the points the higher and the lower die reach.

## Data Model

- **M001-POSITION** (private): `_Position(mine: Counts, theirs: Counts)`, frozen and slotted: the side to move's counts and its opponent's, each in its own numbering. Hashable, so it keys the search layers. Built from a `Board`, and turned back into a validated `Board` for each finished branch.
- **M002-BRANCH** (private): `_Branch(moves: tuple[CheckerMove, ...], position: _Position)`: one way to play the dice of one order, and where it ends.
- **M003-POSITION-KEY**: `PositionKey`, a `NewType` of `bytes`; equal keys mean equal positions for boards of the same variant and the same side on roll.
- **M004-PLAY-RESULT**: `tuple[Play, ...]`, never empty, sorted by L002 (greatest first), one play per final position.
- **M005-BOARD-FIXTURE-FILE-V1**: the JSON file.
  - Header: `format` = `"backgammon-board-fixtures"`, `version` = `1`, an informative `note`, and (goldens only) `rules`, an object mapping each rule tag to its one-sentence statement.
  - `fixtures`: a non-empty array of fixtures.
  - **V001-FILE-HEADER**: `format` and `version` match exactly (BG-14's V007); `fixtures` is not empty.
  - **V002-RULE-VOCABULARY**: every tag a fixture names is declared in `rules`, and every declared tag is used by at least one fixture.
- **M006-GOLDEN-FIXTURE**: one entry of `fixtures`.
  - Fields: `id` (kebab-case, unique), `description` (non-empty: the position and why its plays are the legal ones), `rules` (tags, optional in the format, present on every golden), `checkers` (`white` and `black`, 26 counts each in that side's own numbering: 0 off, 1 to 24 the points, 25 the bar), `dice` (`roller`, the side to move, and `values`, the two dice as rolled), `plays` (optional in the format, present on every golden), and no `cube` (centred; the cube does not affect legal moves).
  - `plays`: every legal play, in any order; each play is a list of checker moves `[from, to]` in the roller's numbering (25 = the bar, 0 = off), one die per move, in an order in which they can be played; the empty play is `[]`.
  - **V003-FIXTURE-FIELDS**: the BG-14 rules: kebab-case unique ids, non-empty descriptions, 26 non-negative integers per side, no point held by both sides, a known roller, two dice from 1 to 6.
  - **V004-GOLDEN-FIELDS**: each side has exactly 15 checkers (standard backgammon); each expected play is written with moves that exist on the board; the expected plays end in pairwise different positions.
- **Immutability.** Every new type is frozen and slotted or a `NewType`; results are tuples. **Follows:** PY301, PY319. **Avoids:** PZ214, PZ206.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ILLEGAL-MOVE-ERROR**: `IllegalMoveError` is an `EngineError` and a `ValueError`, but not an `InvalidValueError` (F009).
- **U002-KEY-START**: the start position's key is `e073f00130e073f00130`, whose base64 form is GNU Backgammon's starting Position ID `4HPwATDgc/ABMA` (F008).
- **U003-KEY-SIDE-ORDER**: with White on roll, one White checker on the bar and everything else borne off, only bit 49 is set: the side not on roll comes first (F008, Q006).
- **U004-KEY-SIZE**: 10 bytes for standard backgammon whatever the position; 7 bytes for a one-checker variant; all checkers off gives zero bytes (F008).
- **U005-LEGAL-MOVES-OPENING**: the moves of each die from the start position, parametrised over the six faces (F001).
- **U006-LEGAL-MOVES-BLOCKS-AND-HITS**: a point with two opposing checkers is closed; a blot is hit; the move records it (F001).
- **U007-LEGAL-MOVES-BAR**: with a checker on the bar only the entering move is listed; a closed entry point leaves none; an entry can hit (F001, E002).
- **U008-LEGAL-MOVES-BEAR-OFF**: exact die; higher die from the highest point; higher die refused from a lower point; refused with a checker outside or on the bar; moves inside the home board stay legal (F001, E007).
- **U009-APPLY-MOVE**: an ordinary move, a hit (the blot goes to the opponent's bar), a bear-off, an entry (F002).
- **U010-APPLY-MOVE-ILLEGAL**: parametrised: no checker on the starting point, a closed landing point, a wrong hit flag either way, a bear-off with a checker outside, a non-entering move with a checker on the bar; the message names the legal moves (F002, E014).
- **U011-APPLY-PLAY**: a two-move play, the empty play, and an illegal second move (F003).
- **U012-PLAYS-MAXIMUM-DICE**: a legal 3 that would leave no 6 is excluded (F005).
- **U013-PLAYS-HIGHER-DIE**: either die but not both gives the higher; when only the lower can move it is played (F006).
- **U014-PLAYS-DOUBLES**: four moves; one, two and three moves of a partial double; no move (F004, E008).
- **U015-PLAYS-NO-MOVE**: a dance and a blocked checker give `(Play(),)`; so does a side with every checker off (E001, E002, E011).
- **U016-PLAYS-LAST-CHECKER**: one die of a non-double and two moves of a double bear off the last checker (E004, E005).
- **U017-PLAYS-CANONICAL**: the 6-5 opening gives exactly `24/18 18/13`, `24/18 13/8`, `24/18 8/3`, `13/7 13/8`, `13/7 8/3`, `13/7 7/2`, `8/2 8/3`, in that order; a hit belongs to the first move that lands on the blot; `2/off(6)` represents the lone checker on the 2-point (F007).
- **U018-PLAYS-SAME-POINTS-DIFFERENT-HITS**: two plays end on the same points but hit different blots, and both are kept (E009).
- **U019-PLAYS-BLACK-AND-VARIANTS**: Black's opening plays equal White's; a three-checker variant bears off correctly (E012, E013).
- **U020-PUBLIC-API**: the new names are exported from `backgammon_engine` and `backgammon_engine.movegen`; `__all__` lists exactly the modules' public names; the engine declares no dependency (F010).
- **U021-DOCTESTS**: every docstring example runs (N005).

**Property Test Scenarios** (Hypothesis, at the active profile's size, over `positions()`)

- **U022-PROP-SOUND**: every play is a sequence of legal moves, each legal where it is played, using dice of the roll (F001, F004).
- **U023-PROP-COMPLETE**: a random way of playing the roll that follows the dice rules ends in the final position of some play (F004, F005, F006).
- **U024-PROP-MAXIMAL-DICE**: every play uses the most dice that any way of playing can use (found by brute force over `legal_moves`), or bears off the last checker (S005, F005).
- **U025-PROP-HIGHER-DIE**: when a non-double allows one die at most, the plays are exactly the moves of the higher die, or of the lower when the higher cannot move; examples come from `positions()` and from `one_die_positions()` (S005, F006).
- **U026-PROP-BAR-FIRST**: in every play the entering moves come first, and no other checker moves while one is still on the bar (S005, F001).
- **U027-PROP-CONSERVATION**: after every play each side still has its variant's checkers; the mover's tray gains one checker per bear-off and the opponent's bar one per hit (S005).
- **U028-PROP-PIP-ARITHMETIC**: a play lowers the mover's pip count by the distance its moves cover and raises the opponent's by the point of each hit (S005).
- **U029-PROP-DISTINCT-POSITIONS**: the plays end in pairwise different positions, compared by key (F007).
- **U030-PROP-MIRROR-SYMMETRY**: the other side on the flipped board gets exactly the same plays (F004).
- **U031-PROP-DICE-ORDER**: `Dice(a, b)` and `Dice(b, a)` give exactly the same plays (F004).
- **U032-PROP-KEY**: two properties: decoding a key with a test-side decoder gives back the board's counts, and flipping the board and the side gives the same key (F008).

**Integration Test Scenarios**

- **I001-GOLDENS**: every golden passes against every generator listed in the golden suite: the same set of final positions as its expected plays (S003).
- **I002-GOLDEN-FILE**: the file is board fixture format version 1 with valid fixtures (V001, V003, V004), the rule vocabulary is consistent (V002), and every rule has at least one golden (S003, S004).
- **I003-BACKEND-GATES**: `make test-backend` passes with 100% engine branch coverage; `HYPOTHESIS_PROFILE=ci` runs the properties in reasonable time (S006, N003).
- **I004-DOCS-BUILD**: `make docs` renders the rules page and the API pages of the new modules with warnings as errors (S007).
- **I005-FULL-CHECK**: `make check` and `uv run pre-commit run --files <changed files>` pass.

**Test Data Requirements**

- **T001-GOLDEN-POSITIONS**: 61 goldens in `contracts/fixtures/golden-positions.json`: 8 opening positions (both sides, doubles included), moves, hits and blocks, bar entry (dance, partial entry, hits, doubles), maximum dice, the higher die, doubles and partial doubles, and bear-off (exact, higher die, all home, the hit that suspends it, the last checker, no move). Small, targeted positions: spare checkers wait on the mover's ace point or in its tray, where they cannot move (Q010).
- **T002-BUILDERS**: `position()` and `notation()` in `backend/engine/tests/builders.py`.
- **T003-STRATEGIES**: `positions()`, `one_die_positions()`, `with_rolls()`, `stacks()`, `dice_rolls` and `non_double_rolls` in `backend/engine/tests/strategies.py`.
- **T004-GOLDEN-LOADER**: `backend/engine/tests/goldens.py`.

## Risk Assessment

- **R001-WRONG-GOLDEN**: a golden derived by hand can be wrong, and an oracle that agrees with a wrong golden would hide it. Impact high, probability medium. Mitigation: every golden is derived by hand before the oracle runs on it; disagreements are re-derived by hand, never resolved by copying the oracle; each description records the reasoning so a reviewer can redo it; an optional GNU Backgammon cross-check needs the owner's approval (C006, Q011).
- **R002-SLOW-PROPERTIES**: the oracle runs in every property, at 2,000 examples in CI. Impact medium, probability medium. Mitigation: the transposition merge (seven times faster on doubles in a scratch measurement), stacked positions, timings recorded at the checkpoints (N003, Q003). Measured: the CI backend run grows from about 30 s to about 1.5 minutes; at 100,000 examples, the nightly run (BG-18) should budget about half an hour for these properties without coverage.
- **R003-KEY-SIDE-ORDER**: GNU Backgammon's documentation could put the side on roll first, which would change every key. Impact low for BG-8 (deduplication does not depend on the order), medium for BG-11. Mitigation: the order is one constant tuple in `keys.py`, pinned by U003; BG-11 checks it against GNU Backgammon's documented vectors (Q006).
- **R004-FORMAT-DRIFT**: BG-14's parser lives on another branch. Impact medium. Mitigation: the goldens keep its header and fields, add only optional ones, and a Python test checks the same constraints (I002, Q008).
- **R005-CANONICAL-PLAY-LOCK-IN**: BG-9 and BG-10 must produce the same representatives. Impact medium. Mitigation: the order (L002) is defined independently of the search, so any generator that sees every branch, or keeps the greatest prefix when it merges, finds the same play; unit tests pin examples (Q004).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so BG-9 to BG-12 can rely on them.

### Q001-MODULE-LAYOUT
**Question:** Where do the oracle, the single-move rules and the position key live?

**Decision:** `movegen/reference.py` holds `legal_moves`, `apply_move`, `apply_play` and `reference_plays`; `movegen/__init__.py` re-exports them. The position key lives at the top of the engine, in `keys.py`.

**Rationale:** one module that reads top to bottom is the easiest way to see that the oracle follows the rules. The key describes a board, not move generation, and BG-11's `codecs.py` will build the Position ID on it, so it sits beside `board.py` instead of inside `movegen/`. A module named `position_key.py` would clash with the function it exports, hence `keys.py`.

**Impact:** BG-9 adds its fast generator as another module of `movegen/`; BG-11 imports `backgammon_engine.keys`.

### Q002-FUNCTIONS-NOT-CLASSES
**Question:** Should the generator be a class implementing a protocol, so BG-9 can provide a second implementation?

**Decision:** plain functions: `reference_plays(board, side, dice) -> tuple[Play, ...]`. BG-9's `legal_plays()` takes the same arguments and returns the same type. The golden suite lists its generators as functions.

**Rationale:** the build plan names `legal_plays()` and `play_graph()` as functions, and a generator has no state; a protocol with one implementation would be speculative (Z202, Z113). A list of functions in the golden suite is all BG-9 needs.

**Impact:** BG-9 appends `legal_plays` to the generator list of `test_goldens.py`.

### Q003-MERGING-TRANSPOSITIONS
**Question:** Should the oracle enumerate every sequence of moves, or merge sequences that reach the same position?

**Decision:** it plays the dice layer by layer and, within one order of the dice, keeps one branch per position reached, the greatest under L002.

**Rationale:** two partial plays that reach the same position with the same dice still to play can continue in exactly the same ways, so merging them changes nothing but the time. A scratch measurement on 300 random standard positions showed the same plays for every roll (200 positions × 36 rolls), with doubles taking about 3 ms on average and 11 ms at worst, against 20 ms and 100 ms for full enumeration, which would flirt with Hypothesis's 200 ms deadline. The rule that a branch stops when the next die cannot be played is kept as it is.

**Impact:** the docstring states the argument; the completeness property (U023) checks the result against random ways of playing that the merge never sees.

### Q004-CANONICAL-PLAY
**Question:** Several move sequences can reach the same final position. Which one represents the play, and in what order are the plays returned?

**Decision:** the greatest sequence when sequences are compared move by move, each move by `(from_point, die)` (L002). Plays are returned sorted by the same order, greatest first.

**Rationale:** the rule is independent of how a generator searches, so BG-9 and BG-10 can reproduce it exactly, and it gives natural representatives: `13/7 7/2` rather than `13/8 8/2`, the hit on the first checker to land, entering moves first, the 6 rather than the 5 for a lone checker on the 2-point. A one-move bear-off of the last checker (`5/off` with the 6) beats a two-move one (`5/4 4/off`), which reads better.

**Impact:** the goldens compare final positions only (Q009); the unit tests pin representatives and order; BG-10 can use this order for deterministic leaf ids.

### Q005-LAST-CHECKER-AND-HIGHER-DIE
**Question:** How do the maximum-dice and higher-die rules treat a play that bears off the last checker with dice left?

**Decision:** such a branch counts as using every die of the roll. The higher-die rule applies only when the most any branch uses is one die.

**Rationale:** the game is over, so the unused dice are not a choice, and the play must not be filtered out by a longer branch elsewhere. With that convention, a lone checker on the 2-point and 6-5 gives two complete branches (with the 6 and with the 5) that merge into one play, and the higher-die rule is not needed to pick it.

**Impact:** the maximal-dice property (U024) uses the same convention.

### Q006-POSITION-KEY-LAYOUT
**Question:** Which GNU Backgammon key, which byte layout, and which side first?

**Decision:** the 80-bit key that the Position ID encodes (L003): for each side, ones for the checkers of each of its points 1 to 24 and its bar, each slot closed by a zero; bits packed little-endian within bytes; the side not on roll first, then the side on roll, as GNU Backgammon's key function walks its board array (the opponent at index 0, the side on roll at index 1). Keys have `ceil((2 × checkers + 50) / 8)` bytes: 10 for standard backgammon.

**Rationale:** BG-11 shares the key rather than duplicating it (Z203). The packing reproduces GNU Backgammon's start Position ID (`4HPwATDgc/ABMA`, U002), but the start is symmetric, so it cannot confirm the side order, and GNU Backgammon's documentation is not in the repository. Deduplication only needs a key that is injective for one side on roll, which any order gives.

**Impact:** BG-11 checks the side order against an asymmetric documented Position ID before publishing IDs, and swaps one tuple in `keys.py` if needed; nothing stored depends on the order yet.

### Q007-ILLEGAL-MOVE-ERROR
**Question:** What does applying a move check, and what does it raise?

**Decision:** `apply_move` accepts exactly the moves of `legal_moves(board, side, move.die)`, so bar first, closed points, the bear-off rules and the hit flag are all checked, and raises `IllegalMoveError`, a new `EngineError` that is also a `ValueError`, listing the legal moves for that die. `apply_play` applies its moves through it.

**Rationale:** half-checked mechanics would let an illegal bear-off through silently; one check against the single-move rule is simple and complete. The error differs from `InvalidMoveError`, which BG-7 raises for moves that no board allows.

**Impact:** BG-12's `evolve` can apply recorded plays with `apply_play`; a corrupt event fails loudly instead of building a wrong board.

### Q008-FIXTURE-FORMAT
**Question:** What format do the goldens use, given that BG-14 already defined board fixture format version 1 and its parser?

**Decision:** keep format version 1 exactly: `format` `"backgammon-board-fixtures"`, `version` 1, and BG-14's fixture fields (`id`, `description`, `checkers`, `dice`, `cube`). Add optional fields: a top-level `rules` vocabulary, and per fixture `rules` and `plays`. The file is `contracts/fixtures/golden-positions.json`; `contracts/README.md` is the format's documentation.

**Rationale:** BG-14's parser checks the header and the fields it knows and ignores the rest (its E007 anticipated "the goldens' expected plays"), so the frontend can read the goldens as they are, and `.claude/rules/contracts.md` asks for new fields to be optional. `dice.roller` already says whose turn it is. Moves are `[from, to]` pairs in the slot numbers the counts already use, which needs no notation parser on either side; the die and the hit follow from the board.

**Impact:** to switch, BG-14's loader imports `contracts/fixtures/golden-positions.json` instead of its stand-in (its Q008); its no-dice and cube examples can stay as extra rendering fixtures. A breaking change would bump the version.

### Q009-GOLDEN-COMPARISON
**Question:** Should the golden suite compare whole plays (moves, order, dice, hits) or final positions?

**Decision:** final positions: the set of final positions of the generated plays must equal the set of final positions of the expected plays, and the counts must match.

**Rationale:** a golden pins legality, which is what a person verifies by hand; asking the person to also work out the canonical representative would make goldens slower to write and easy to get wrong without making them more meaningful. The representative is pinned by the unit tests (U017) and by BG-9's differential tests. Expected final positions are computed with the test helper `relocate`, independently of the engine's `apply_move`.

**Impact:** an expected play may be written in any playable order; a typo that puts a checker where there is none fails loudly when the board is built.

### Q010-GOLDEN-POSITION-DESIGN
**Question:** How can positions with 15 checkers a side stay small enough to verify by hand?

**Decision:** in middle-game goldens the mover's spare checkers wait on its ace point, where they cannot move while a checker is outside the home board; in bear-off goldens they are borne off. The opponent's spare checkers sit where the mover cannot reach. Eight goldens use the starting position, seven have Black to move, and a few use realistic structures (a prime, a closed point on the way).

**Rationale:** each golden then has one to four movable checkers and at most sixteen plays, each derivable by listing the moves of each die in both orders. Realistic openings exercise the combinatorics; Black goldens exercise the side argument.

**Impact:** the frontend renders tall stacks and full trays from these fixtures, which BG-14's geometry already handles.

### Q011-HAND-VERIFICATION
**Question:** How is "hand-verified" made concrete?

**Decision:** each golden's plays were derived by hand first, by listing the legal moves of each die from each position reached, in both orders, applying the dice rules, and merging equal final positions; its description records the key steps. The oracle ran on the goldens only afterwards; any disagreement was re-derived by hand before deciding which side was wrong, and the plan's log records the outcome.

**Rationale:** the goldens are only an independent check if they do not come from the code under test.

**Impact:** a reviewer can re-check any golden from its description alone; the GNU Backgammon cross-check stays optional and needs the owner's approval.

### Q012-PROPERTY-POSITIONS
**Question:** BG-7's `boards()` spreads checkers almost uniformly, so the mover is almost never bearing off. What do the movegen properties draw?

**Decision:** a new `positions()` strategy (L006) returns a board and the side to move: an explicit number of checkers on the mover's bar; the mover's other checkers stacked on a few slots of an area (anywhere, the home board and the tray, points 1 to 9 and the tray) or forming a runner position; the opponent's checkers stacked on free slots, in front of the runner when there is one. Variants with 1 to 15 checkers are drawn as in BG-7. The maximal-dice and higher-die properties also draw from `one_die_positions()`, which builds rolls that allow one die at most.

**Rationale:** stacks give realistic positions with closed points, and the areas make bearing off and coming home common instead of practically impossible. `event()` labels and `--hypothesis-show-statistics` showed that a first version reached the bar in 3% of the examples and never reached the case where only the lower die can move; with the bar count, the runners and the targeted strategy, each case fires in roughly 6% to 40% of the examples.

**Impact:** BG-9's differential properties can reuse `positions()`.

### Q013-FIXTURE-LOADER
**Question:** Who reads the fixture file, and where does the reader live?

**Decision:** `backend/engine/tests/goldens.py`, imported by the tests as `goldens` (through the existing `pythonpath` entry), resolves `contracts/fixtures/golden-positions.json` from the repository root, checks the shape and returns typed goldens.

**Rationale:** the engine does no I/O (ADR-002), and fixtures are test data (Z308). A typed reader with clear messages makes a malformed fixture fail at collection with the fixture's id and field.

**Impact:** BG-9 and BG-10 reuse the loader; the protocol package (BG-19) may later own JSON shapes for the wire.

### Q014-RULES-PAGE
**Question:** Where does "the rules page lists every rule with a golden" live?

**Decision:** a new page, `.knowledge/01-game-domain/02-move-rules.md`, mirrored into the docs site's "Game domain" chapter. It states each rule, lists its goldens by id, and explains the oracle, the canonical play, the key, the goldens and the properties.

**Rationale:** the game-domain chapter already explains the vocabulary; the rules are its natural next page, and the mirror needs no configuration change.

**Impact:** the chapter index and the master index gain a line; the vocabulary page points to the new page.
