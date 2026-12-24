# Position and Match IDs

GNU Backgammon names a position with a **Position ID**, 14 characters such as `4HPwATDgc/ABMA` (the starting position), and the state of a match with a **Match ID**, 12 characters such as `QYkqASAAIAAA`. `backgammon_engine.codecs` writes and reads both, so a position can be pasted from GNU Backgammon or eXtreme Gammon, exported for analysis, used to name a fixture, and, from M3, stored in a database column. This page explains both formats with a worked example each, how the Match ID maps to the engine's match state (see the [match flow](05-match-flow.md)), what it cannot hold, the errors, the fixtures and the tests.

## In one minute

```python
from backgammon_engine import (
    Side,
    decode_match_id,
    decode_position_id,
    encode_match_id,
    encode_position_id,
    starting_board,
)

encode_position_id(starting_board(), Side.WHITE)  # '4HPwATDgc/ABMA'
board = decode_position_id("sGfwATDgc/ABMA", Side.BLACK)  # White has opened 3-1

state = decode_match_id("QYkqASAAIAAA", "4HPwATDgc/ABMA")  # GNU Backgammon's example
encode_match_id(state)  # 'QYkqASAAIAAA'
```

| Function | What it does |
|---|---|
| `encode_position_id(board, side)` | The Position ID of `board` with `side` on roll |
| `decode_position_id(position_id, side, variant=STANDARD)` | The board, with `side` on roll |
| `encode_match_id(state)` | The Match ID of a `MatchState`; the board goes in the Position ID |
| `decode_match_id(match_id, position_id=None, *, settings=None, game_number=None)` | The `MatchState`, its board taken from the Position ID |

Both IDs are bit strings written six bits to a character in base64 (`A-Z`, `a-z`, `0-9`, `+` and `/`), after packing the bits from the lowest bit of the first byte upwards. The decoders are strict: they accept exactly the strings the encoders write, so every ID they accept encodes back to itself, and every other string is refused with a message that says what is wrong.

## The Position ID

A Position ID is the position key that the move generators deduplicate plays with (see the [move rules](02-move-rules.md)), padded to 80 bits. For the side **not on roll**, then the side on roll, each of its points from 1 to 24 and then its bar is written as one `1` bit per checker followed by a `0` bit; borne-off checkers are implied by the checker count. Fifteen checkers a side and 50 separators fill the 80 bits exactly; with checkers borne off, or in a variant with fewer checkers, zero bits pad the rest. 80 bits are 13 characters and 2 bits, so the 14th character carries two bits and four zero bits: a Position ID always ends with `A`, `Q`, `g` or `w`. A variant with more than 15 checkers a side has no Position ID.

### A worked example

White has opened 3-1 by playing 8/5 6/5, and Black is on roll. Its Position ID is `sGfwATDgc/ABMA`. To read it:

1. **Characters to numbers.** Each character is its place in the alphabet: `s G f w | A T D g | c / A B | M A` are `44 6 31 48 | 0 19 3 32 | 28 63 0 1 | 12 0`.
2. **Numbers to bytes.** Each group of four characters is 24 bits, three bytes: `101100 000110 011111 110000` is `b0 67 f0`; then `01 30 e0`, `73 f0 01`, and `30` (with the four padding bits). The key is `b0 67 f0 01 30 e0 73 f0 01 30`.
3. **Bytes to bits.** Each byte is read from its lowest bit: `b0` is `10110000`, so its bits 0 to 7 are `0 0 0 0 1 1 0 1`.
4. **Bits to checkers.** The bits are runs of `1`s, each closed by a `0`, one run per slot:

| Side | Slots | Bits | Checkers |
|---|---|---|---|
| White (not on roll) | points 1 to 4 | `0 0 0 0` | none |
| | point 5 | `1 1 0` | 2 |
| | point 6 | `1 1 1 1 0` | 4 |
| | point 7 | `0` | none |
| | point 8 | `1 1 0` | 2 |
| | points 9 to 12 | `0 0 0 0` | none |
| | point 13 | `1 1 1 1 1 0` | 5 |
| | points 14 to 23 | ten `0`s | none |
| | point 24 | `1 1 0` | 2 |
| | bar | `0` | none |
| Black (on roll) | its 24 points, then its bar | `00000 111110 0 1110 0000 111110 0000000000 110 0` | 5 on its 6-point, 3 on its 8, 5 on its 13, 2 on its 24: the start |

White has 15 checkers on the board, so none borne off, and so has Black.

### The side order

The starting position is the same for both sides, so it cannot tell which side the key writes first. This example can: written the other way round, Black first, the same position would be `4HPwATCwZ/ABMA`. GNU Backgammon writes its board array in order, the side not on roll first (the side on roll is the one its move generator moves), which gives `sGfwATDgc/ABMA`; the IDs quoted for replies to an opening move likewise end with the starting half, `…ATDgc/ABMA`, because the side to reply has not moved. The engine's key, `position_key`, writes the side not on roll first, as BG-8 assumed. GNU Backgammon itself was not run to check it: with the owner's approval to install it, `set board sGfwATDgc/ABMA` should show the side on roll in its starting position and the other with its 5-point made.

## The Match ID

A Match ID packs 72 bits, nine bytes, into 12 characters, with no padding. The fields, from bit 0 (GNU Backgammon's manual numbers them from 1), and what the engine puts in them; White is player 0 and Black player 1:

| Bits | Field | GNU Backgammon's values | From the engine's state |
|---|---|---|---|
| 0-3 | Cube | log2 of the value: 0 to 15 | `game.cube.value`; 1 without a game |
| 4-5 | Cube owner | 0, 1, or 3 for centred | `game.cube.owner`; centred without a game |
| 6 | Player on roll | 0 or 1 | `game.turn`; player 0 without a game |
| 7 | Crawford | 1 in the Crawford game | `crawford is CRAWFORD` |
| 8-10 | Game state | 0 no game, 1 playing, 2 game over, 3 resigned, 4 dropped | 0, 1 or 2: see below |
| 11 | Turn | the player who must act | the player on roll, or its opponent while an offer is pending |
| 12 | Double | 1 while a double is offered | `phase is CUBE_OFFERED` |
| 13-14 | Resignation | 0 none, 1 single, 2 gammon, 3 backgammon | `resignation` |
| 15-17, 18-20 | Dice | 0 before the roll, else 1 to 6 | `game.dice`, in the order rolled |
| 21-35 | Match length | 0 for a money game | `settings.length` |
| 36-50, 51-65 | Scores | player 0's, then player 1's | `score.white`, `score.black` |
| 66 | Jacoby | set in a money game without the Jacoby rule | `settings.jacoby` |
| 67-71 | Unused | 0 | 0 |

The first 66 bits are GNU Backgammon's documented layout. The Jacoby bit came later, written so that older IDs, whose padding is zero, read as GNU Backgammon's default, the rule in use; every match ID, and every money ID with the rule, therefore look exactly as the documented layout says. Its meaning is recalled rather than checked against GNU Backgammon: `set jacoby off` and a new money game there should give a Match ID ending in `E`.

### A worked example

GNU Backgammon's manual gives `QYkqASAAIAAA` for a 9-point match at 2-4, where player 0 owns a 2-cube and player 1 has rolled 5-2. The characters give the bytes `41 89 2a 01 20 00 20 00 00`, and the bits, from bit 0:

| Bits | Field | Value | In the engine |
|---|---|---|---|
| `1000` | Cube | 1 | a 2-cube |
| `00` | Cube owner | 0 | White owns it |
| `1` | Player on roll | 1 | Black's turn |
| `0` | Crawford | 0 | not the Crawford game |
| `100` | Game state | 1 | a game is being played |
| `1` | Turn | 1 | Black acts: no offer is pending |
| `0` | Double | 0 | |
| `00` | Resignation | 0 | |
| `101`, `010` | Dice | 5 and 2 | dice on the board: `AWAITING_PLAY` |
| `100100000000000` | Match length | 9 | a 9-point match |
| `010000000000000`, `001000000000000` | Scores | 2 and 4 | White 2, Black 4 |
| `0`, `00000` | Jacoby, unused | 0 | |

Each field is written lowest bit first, so the cube's `1000` is 1 and the length's `100100000000000` is 1 + 8 = 9. With the Position ID of the board, `decode_match_id("QYkqASAAIAAA", "4HPwATDgc/ABMA")` gives a `MatchState` in `AWAITING_PLAY`, Black to play 5-2, and `encode_match_id` gives the ID back.

### Phases and game states

| Engine state | Game state | Turn | Double | Resignation | Dice |
|---|---|---|---|---|---|
| `GAME_OVER` or `MATCH_OVER`, no game | 0 | player 0 | 0 | 0 | none |
| `TURN_START` | 1 | the side on turn | 0 | 0 | none |
| `AWAITING_PLAY` | 1 | the side on turn | 0 | 0 | the dice |
| `CUBE_OFFERED` | 1 | the doubler's opponent | 1 | 0 | none |
| `RESIGN_OFFERED` | 1 | the resigning side's opponent | 0 | the level | the dice if offered after rolling |
| `GAME_OVER` or `MATCH_OVER`, with a game | 2 | the side on turn | 0 | 0 | none |

Decoding game state 2 gives `MATCH_OVER`, won by the side that has reached the match's length, if one has; otherwise `GAME_OVER`.

### What a Match ID cannot hold

- **The board.** The Position ID holds it, with the side on roll that the Match ID names.
- **Some settings, and the game number.** The Crawford rule, the maximum cube and the variant come from the `settings` argument, which must agree with the ID's length and Jacoby flag; by default, the Crawford rule in a match, a maximum cube of 64 and standard backgammon. The game number defaults to 1 with a game and 0 without.
- **The post-Crawford status.** Only the Crawford game has a flag. Like GNU Backgammon, the decoder makes a game post-Crawford when the match has the Crawford rule, a length of at least 2, and a side with exactly one point to go. During a game this is always right. Between games it is not, just after a side first reaches one point from victory: the next game is the Crawford game, but the ID reads as post-Crawford. At the end of a match won by the leader in a post-Crawford game, the trailer may be further behind, and the ID reads with no status.
- **How a game ended.** The engine keeps the last game but not whether it was won by bearing off, a drop or a resignation, so it writes game state 2 for all of them; IDs with game states 3 and 4 are refused.
- **A forfeit.** A forfeited match is written as its last game, or as no game, and reads back as `GAME_OVER`.

None of this loses a game in play: every state of `TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED` and `RESIGN_OFFERED` that the match decider produces comes back exactly. The match's event log, not its IDs, remains its source of truth.

## Errors

`InvalidPositionIdError` and `InvalidMatchIdError` are `InvalidValueError`s, so `ValueError`s too. They are raised for a string that is not a valid ID, and for a value its format cannot hold: more than 15 checkers a side, a length or score above 32767, a cube above 32768. A board or state error met while building the decoded value is chained to them.

| Error | Raised when | Example message |
|---|---|---|
| `InvalidPositionIdError` | The string has the wrong length or characters | `a Position ID has 14 characters, not 16: '4HPwATDgc/ABMA=='` |
| `InvalidPositionIdError` | Padding bits are set | `'4HPwATDgc/ABMB' is not a Position ID: its last character, 'B', sets padding bits after the 80 bits of the key; a Position ID ends with A, Q, g or w` |
| `InvalidPositionIdError` | The position is impossible | `'AACABAAAAAAAAA' is not a valid position: White's point 1 is Black's point 24, and both sides have checkers there` |
| `InvalidMatchIdError` | The fields contradict each other | `… is not a Match ID: player 1, on roll, has made an offer, so player 0 must act to answer it, not player 1` |
| `InvalidMatchIdError` | The engine cannot hold the state | `… cannot be read: it records a game ended by a resignation (game state 3); a match state does not record how a game ended, so only game states 0, 1 and 2 are read` |
| `InvalidMatchIdError` | The settings disagree | `'cAmgAAAAAAAA' describes a 5-point match, but the settings describe a 7-point match` |

## The fixtures

Every golden position in `contracts/fixtures/golden-positions.json` carries `position_id`, the Position ID of its board with its roller on roll, and the legal-move graph fixtures of `contracts/fixtures/play-graphs.json` carry the same field. A test checks each one against the engine, so the field cannot drift: after changing a golden's checkers, the test names the ID to write. `contracts/README.md` describes the field.

## How it is checked

- **Vectors worked out by hand.** The starting position, the asymmetric 3-1 position with each side on roll, a board with every checker off, a checker on the bar, a one-checker variant; GNU Backgammon's `QYkqASAAIAAA`, and Match IDs for every phase, offer and game state, money with and without the Jacoby rule, the Crawford game, a new match and a finished game. A test-side copy of the field table checks that each part of a state lands in its field.
- **Refusals.** Every rule of the decoders has a malformed ID that breaks it, with its message.
- **Round trips.** Hypothesis properties check that any board of any variant, and any match state the formats can hold, comes back from its IDs; and that any string the decoders accept encodes back to itself, over random strings, random field values, and every string one bit away from a valid ID. The round trips run a quarter of the profile's examples (500 in CI), the one-bit tests a twentieth (100 in CI).
- **Whole matches.** The match decider's state machine checks every state it reaches: during a game the IDs give it back exactly, and between games all but what the list above says they cannot hold.
- **Mutations.** Eleven bugs planted one at a time in the codecs (a missing check, a swapped field, the wrong Jacoby polarity, no post-Crawford inference, the halves of the key swapped) were each caught by the tests.
