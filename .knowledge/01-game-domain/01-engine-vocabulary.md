# Engine Vocabulary

`backgammon_engine` describes a game of backgammon with a small set of immutable value objects. Move generation, the legal-move graph, the codecs and the match decider are all written against them. This page explains what each value holds, how the board stores the checkers, and the invariants every value checks when it is built.

## The value objects

Every type below is importable from `backgammon_engine`. All of them are frozen, slotted dataclasses, except `Side`, an enum, and `Point`, a `NewType`. A value never changes: `dataclasses.replace` builds a new one, and checks it again.

| Type | Module | What it holds |
|---|---|---|
| `Side` | `side` | One of the two players, `WHITE` or `BLACK`, and its `opponent`. The names are labels: the theme picks the checker colours |
| `Point` | `points` | A slot number in one side's own numbering (a `NewType` of `int`) |
| `Dice` | `dice` | The two faces of a roll, from 1 to 6, in the order they were rolled |
| `CheckerMove` | `play` | One checker moved by one die: where from, where to, which die, and whether it hits |
| `Play` | `play` | The checker moves of one turn: none, one, two, or up to four with a double |
| `Board` | `board` | Both sides' checker counts, and the variant they belong to |
| `Cube` | `cube` | The doubling cube's value, and its owner (`None` while it is centred) |
| `Variant` | `variants` | A start layout and the number of checkers per side |
| `MatchSettings` | `state` | The length (`None` for a money game), the Crawford and Jacoby rules, the maximum cube and the variant |
| `Score` | `state` | The points each side has won |
| `GameState` | `state` | One game: the board, whose turn it is, the cube and the dice |
| `MatchState` | `state` | The match: its settings, its phase, the score and the current game |

Behaviour stays out of the dataclasses. `flip`, `pip_count` and `starting_board` are plain functions in `board`; move generation is a set of functions in `movegen`, described on the [move rules](02-move-rules.md) page, with the legal-move graph's own values (`PlayGraph`, `GraphNode`, `GraphEdge`) on the [legal-move graph](04-legal-move-graph.md) page; the match decider arrives in a later ticket.

## Pip numbers and the board

### Two numberings

Each side numbers the 24 points from its own point of view. Its home board is points 1 to 6, and it moves its checkers from its 24-point down toward its 1-point, then off. The two numberings run in opposite directions, so **my point p is my opponent's point 25 − p**, which `opposite(point)` computes.

With White's home board at the bottom right, the points read:

```text
          top row, from left to right
White:  13  14  15  16  17  18 | 19  20  21  22  23  24
Black:  12  11  10   9   8   7 |  6   5   4   3   2   1   <- Black's home board

Black:  13  14  15  16  17  18 | 19  20  21  22  23  24
White:  12  11  10   9   8   7 |  6   5   4   3   2   1   <- White's home board
          bottom row, from left to right
```

### The 26 slots

A side's checkers are counted in 26 slots, indexed by its own numbers (the `Counts` type):

| Slot | Constant | Holds |
|---|---|---|
| 0 | `OFF` | The checkers the side has borne off |
| 1 to 24 | `POINTS` | The checkers on each point |
| 25 | `BAR` | The checkers on the bar |

A slot's number is also the distance its checkers still have to travel: a checker on the bar needs 25 pips, a borne-off checker none. `counts_from({24: 2, 13: 5, 8: 3, 6: 5})` writes a side by hand; those are the standard starting points.

### The board

`Board(white=..., black=..., variant=STANDARD)` stores one 26-slot tuple per side, in GNU Backgammon's layout: each tuple is indexed by its own side's numbers, and `board.counts(side)` returns one of them. Code that works something out for one side reads `board.counts(side)` and `board.counts(side.opponent)`, and translates single points with `opposite`; it never renumbers a whole board. The fields are named after the sides rather than "player" and "opponent", so a stored position keeps its meaning when the turn passes.

### Flipping

`flip(board)` swaps the two tuples: White gets Black's counts and Black gets White's, each still in its own numbering. The result is the board as the other player sees it, so anything worked out for Black on a board can be worked out for White on its flip. Flipping twice gives back an equal board, and the standard start is its own flip.

### Pip counts

`pip_count(board, side)` adds up point × count over points 1 to 24 and the bar, which counts 25; borne-off checkers count nothing. Each side needs 167 pips at the start, and a side with every checker borne off needs none.

## Invariants

Every value checks its invariants when it is built, and raises an error from the engine's hierarchy when one is broken. The four named by the ticket:

| Invariant | Checked by | Error |
|---|---|---|
| No count is negative | `Board` | `NegativeCountError` |
| Each side has exactly its variant's `checkers_per_side` checkers, counting the bar and the borne-off checkers | `Board` | `CheckerCountError` |
| No point holds checkers of both sides: White's point p and Black's point 25 − p are never both occupied (the bars and the borne-off trays are not shared) | `Board` | `SharedPointError` |
| The game has dice exactly while the match awaits a play (`Phase.AWAITING_PLAY`) | `MatchState` | `DicePhaseError` |

The other values check their own rules:

| Invariant | Checked by | Error |
|---|---|---|
| Each side has exactly 26 slots | `Board` | `InvalidBoardError` |
| A die shows 1 to 6 | `Dice` | `InvalidDiceError` |
| A checker moves from a point or the bar to a lower point or off; the distance is the die, except when bearing off with a higher die; bearing off never hits | `CheckerMove` | `InvalidMoveError` |
| A play has at most four moves, and more than two only when they all use the same number | `Play` | `InvalidMoveError` |
| The cube shows a power of two | `Cube` | `InvalidCubeError` |
| A variant has at least one checker per side, its layout holds them all in 26 non-negative slots, and the two sides never start on one point | `Variant` | `InvalidVariantError` |
| A match is played to at least 1 point; the Crawford rule only applies to matches and the Jacoby rule only to money games; the maximum cube is a power of two | `MatchSettings` | `InvalidSettingsError` |
| No score is negative; the board belongs to the match's variant; the cube is not above the match's maximum | `Score`, `MatchState` | `InvalidStateError` |
| `opposite` only takes points 1 to 24, and `counts_from` only slots 0 to 25 | `points` | `InvalidPointError` |

A board reports the first broken rule in a fixed order: for White, then Black, the slot count, negative counts and the total; then shared points. A board and its flip therefore always raise the same kind of error.

### The error hierarchy

Everything the engine raises on purpose is an `EngineError`. The errors raised while building a value are also `ValueError`s, so generic validation code handles them, and `UnknownVariantError`, which `get_variant` raises for a name that is not registered, is also a `LookupError`. `IllegalMoveError` is raised when a move is applied to a position that does not allow it; the move itself is a valid value, so it is not an `InvalidValueError`, but it is a `ValueError`.

```mermaid
flowchart BT
    InvalidValueError --> EngineError
    UnknownVariantError --> EngineError
    IllegalMoveError --> EngineError
    InvalidPointError --> InvalidValueError
    InvalidBoardError --> InvalidValueError
    InvalidDiceError --> InvalidValueError
    InvalidMoveError --> InvalidValueError
    InvalidCubeError --> InvalidValueError
    InvalidVariantError --> InvalidValueError
    InvalidSettingsError --> InvalidValueError
    InvalidStateError --> InvalidValueError
    NegativeCountError --> InvalidBoardError
    CheckerCountError --> InvalidBoardError
    SharedPointError --> InvalidBoardError
    DicePhaseError --> InvalidStateError
```

## Variants

A variant that changes only the start position and the number of checkers is data: a `Variant(name, start_layout, checkers_per_side)` in the read-only registry `VARIANTS`, found with `get_variant(name)`. Nothing in the engine assumes 15 checkers: a board takes its checker count from its variant. Only standard backgammon (`STANDARD`: two checkers on the 24-point, five on the 13, three on the 8 and five on the 6) is registered for now. A variant whose movement differs would need a move-rules strategy as well, not just data.

## Match state and phases

A match is always in one of the six phases of ADR-004:

| Phase | What happens |
|---|---|
| `TURN_START` | The side on turn may double, offer to resign, or roll |
| `AWAITING_PLAY` | The dice are rolled and the side on turn must play them |
| `CUBE_OFFERED` | The side on turn has doubled; its opponent takes or drops |
| `RESIGN_OFFERED` | The side on turn has offered to resign; its opponent accepts or rejects |
| `GAME_OVER` | A game has ended and the next one has not started |
| `MATCH_OVER` | The match has ended |

`MatchState` holds the phase, so the decider's transition table can be keyed by it, along with the settings, the score and the current game (`None` before the first one). `GameState` holds what a player needs to choose a move: the board, the side on turn, the cube and the dice. Only `AWAITING_PLAY` has dice; the cube's limit and the variant come from `MatchSettings`. The match decider adds the commands, the events and the fields only it needs.

## Testing the invariants

Unit tests build each violation by hand. Hypothesis properties check the board over generated positions, both standard ones and positions from test-only variants with 1 to 15 checkers a side:

- **Checker conservation:** every generated board holds its variant's checkers; moving or hitting a checker keeps them all; one checker more or fewer is refused.
- **Pip arithmetic:** a pip count adds up every checker's own number; a move saves exactly its distance, and a hit on my point p costs the opponent p pips.
- **Mirror symmetry:** flipping twice gives back the board; flipping swaps the sides and their pip counts; the opponent's mirrored move on the flipped board gives the flipped result; a board and its flip are valid or invalid together.

The `HYPOTHESIS_PROFILE` environment variable sets the number of examples: `dev` (100 per property, the default), `ci` (2,000, used by CI) or `nightly` (100,000). For example, `HYPOTHESIS_PROFILE=ci uv run pytest backend/engine`. `make test-backend` fails if the engine's branch coverage drops below 100%.
