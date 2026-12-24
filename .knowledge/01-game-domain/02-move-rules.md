# Move Rules

Which checker moves and which plays the rules allow is the subtlest part of the engine. `backgammon_engine.movegen` answers it with a reference generator written to be obviously right rather than fast, and 61 golden positions, checked by hand, pin every rule down. This page states the rules as the engine applies them, lists the goldens of each rule, and explains how the generator, its canonical plays and its position keys work. The vocabulary (sides, pip numbers, `CheckerMove`, `Play`, `Board`) is on the [engine vocabulary](01-engine-vocabulary.md) page.

## The rules and their goldens

Every rule is worked out for the side to move, in its own pip numbers: its home board is points 1 to 6, its bar is slot 25 and its tray slot 0. The goldens live in `contracts/fixtures/golden-positions.json`; each one names the rules it pins down, which the tables below list.

### Moving a checker

| Rule | What it says | Goldens |
|---|---|---|
| `blocked-point` | No checker lands on a point that holds two or more opposing checkers, not even on the way, when one checker uses both dice | `opening-6-5`, `opening-6-4`, `opening-6-1`, `opening-3-1`, `opening-2-1`, `opening-5-5`, `opening-6-6`, `opening-6-1-black`, `one-order-only`, `escape-the-prime`, `blocked-no-move`, `trapped-behind-a-prime`, `doubles-no-move`, `bear-off-no-move` |
| `hit` | A checker that lands on a single opposing checker, a blot, sends it to the bar; plays that leave the mover's checkers on the same points but hit different blots are different plays | `hit-on-the-way`, `hit-twice-or-once`, `hit-or-not`, `bar-enter-with-or-without-a-hit`, `bar-two-enter-with-a-hit`, `black-bar-enter-with-a-hit`, `doubles-hit-three-blots`, `bear-off-hit-a-blot` |

### Entering from the bar

| Rule | What it says | Goldens |
|---|---|---|
| `bar-entry` | A side with checkers on its bar must enter them, in the opponent's home board (point 25 − die), before any other checker moves | `bar-dance`, `bar-double-dance`, `bar-enter-then-any-checker`, `bar-enter-with-or-without-a-hit`, `bar-only-one-die-enters`, `bar-higher-die`, `bar-partial-entry`, `bar-two-enter-with-a-hit`, `bar-double-entry`, `bar-double-partial`, `bar-four-enter`, `bar-three-enter-with-ones`, `bar-entry-runs-home`, `black-bar-partial-entry`, `black-bar-enter-with-a-hit`, `bear-off-suspended-by-a-hit` |
| `dance` | No checker on the bar can enter, so the side cannot move at all | `bar-dance`, `bar-double-dance` |
| `partial-entry` | Only some of the checkers on the bar can enter: the others stay there, and no other checker moves | `bar-partial-entry`, `black-bar-partial-entry` |

### Using the dice

| Rule | What it says | Goldens |
|---|---|---|
| `maximum-dice` | A play uses as many of the dice as possible, trying both orders of a non-double | `maximum-dice-two-checkers`, `maximum-dice-avoid-the-dead-end`, `black-maximum-dice` |
| `higher-die` | When only one die of a non-double can be used, it must be the higher one, if the higher one can be played at all | `bar-higher-die`, `higher-die-either-but-not-both`, `higher-die-only-the-lower-can-move`, `black-higher-die` |
| `doubles` | A double is played four times | `opening-5-5`, `opening-6-6`, `bar-double-dance`, `bar-double-entry`, `bar-four-enter`, `bar-three-enter-with-ones`, `bar-entry-runs-home`, `doubles-two-checkers-one-point`, `doubles-hit-three-blots`, `doubles-come-home-and-bear-off`, `doubles-no-move`, `bear-off-doubles`, `last-checker-with-doubles` |
| `partial-doubles` | When a double cannot be played four times, it is played as many times as possible | `bar-double-partial`, `partial-double-two-moves`, `partial-double-three-moves`, `black-partial-double` |
| `one-order` | The play is legal in only one order of the dice, because the other order is blocked | `opening-6-1`, `opening-6-1-black`, `one-order-only`, `escape-the-prime`, `bear-off-one-order` |

### Bearing off

| Rule | What it says | Goldens |
|---|---|---|
| `bear-off-exact` | Once every checker is home, a checker bears off with the die that matches its point | `bear-off-exact-or-move-down`, `bear-off-small-die-moves-the-big-checker`, `bear-off-doubles` |
| `bear-off-higher-die` | A die higher than a checker's point bears it off only from the highest occupied point; otherwise that die is played inside the home board | `doubles-come-home-and-bear-off`, `bear-off-exact-or-move-down`, `bear-off-small-die-moves-the-big-checker`, `bear-off-higher-die-forced`, `bear-off-higher-die-only-from-the-highest`, `bear-off-must-move-inside`, `bear-off-come-home-then-off`, `last-checker-one-die`, `last-checker-with-doubles`, `black-bear-off` |
| `bear-off-all-home` | Bearing off needs every checker in the home board, counting those that arrived there earlier in the same play | `doubles-come-home-and-bear-off`, `bear-off-after-coming-home`, `bear-off-after-coming-home-two-ways`, `bear-off-come-home-then-off`, `bear-off-straggler-outside`, `bear-off-one-order` |
| `bear-off-hit` | A side hit while bearing off enters that checker and brings it home before bearing off again | `bear-off-suspended-by-a-hit` |
| `last-checker` | Bearing off the last checker ends the play, even with dice left; such a play counts as using every die | `last-checker-one-die`, `last-checker-one-or-two-dice`, `last-checker-with-doubles` |

### Plays and positions

| Rule | What it says | Goldens |
|---|---|---|
| `same-position` | Different moves that end in the same position are a single play | `opening-6-5`, `opening-6-4`, `opening-3-1`, `opening-2-1`, `bar-enter-then-any-checker`, `doubles-two-checkers-one-point`, `bear-off-after-coming-home`, `bear-off-after-coming-home-two-ways`, `bear-off-suspended-by-a-hit`, `last-checker-one-or-two-dice` |
| `no-move` | The roll allows no move: the only play is the empty play | `blocked-no-move`, `trapped-behind-a-prime`, `bar-dance`, `bar-double-dance`, `doubles-no-move`, `bear-off-no-move` |
| `forced-move` | The roll allows exactly one play | `one-order-only`, `escape-the-prime`, `bar-higher-die`, `bar-partial-entry`, `bar-two-enter-with-a-hit`, `bar-double-partial`, `bar-four-enter`, `bar-entry-runs-home`, `black-bar-partial-entry`, `maximum-dice-avoid-the-dead-end`, `higher-die-either-but-not-both`, `higher-die-only-the-lower-can-move`, `black-higher-die`, `doubles-hit-three-blots`, `doubles-come-home-and-bear-off`, `partial-double-two-moves`, `partial-double-three-moves`, `black-partial-double`, `bear-off-higher-die-forced`, `bear-off-doubles`, `bear-off-after-coming-home`, `bear-off-one-order`, `last-checker-one-die`, `last-checker-one-or-two-dice`, `last-checker-with-doubles` |
| `opening` | The standard starting position, with an opening roll, or with a double as on a second roll | `opening-6-5`, `opening-6-4`, `opening-6-1`, `opening-3-1`, `opening-2-1`, `opening-5-5`, `opening-6-6`, `opening-6-1-black` |

## The reference generator

The reference generator lives in `backgammon_engine.movegen.reference`. It favours clarity over speed: the fast generator that serves the AI and the server, described on the [fast move generation](03-fast-move-generation.md) page, and the legal-move graph that serves the interface, described on the [legal-move graph](04-legal-move-graph.md) page, are checked against it. Its public functions are:

| Function | What it returns |
|---|---|
| `legal_moves(board, side, die)` | Every checker move the side may make with one die, ignoring the rest of the roll: entering moves only while a checker is on the bar, no landing on a closed point, a hit on a blot, and bearing off by the exact die or by a higher die from the highest occupied point once every checker is home |
| `apply_move(board, side, move)` | The board after one move. A move that is not one of `legal_moves` for its die, its hit flag included, raises `IllegalMoveError`, whose message lists the legal moves |
| `apply_play(board, side, play)` | The board after the moves of a play, each applied with `apply_move` |
| `reference_plays(board, side, dice)` | Every legal play of the roll, one per final position, never empty |

`reference_plays` works in four steps:

```mermaid
flowchart LR
    roll(["Board, side and roll"])
    orders["Orders of the dice: a then b and b then a, or a double four times"]
    branches["Play the dice one at a time, in every legal way; a branch stops when the next die cannot be played"]
    rules["Keep the branches that use the most dice, then those that use the higher die"]
    plays(["Merge branches by final position; one canonical play each"])
    roll --> orders --> branches --> rules --> plays
```

1. **The orders of the dice.** Both orders of a non-double, and four times the same number for a double.
2. **Every way to play them.** For each order, the generator plays the dice one at a time, with every move `legal_moves` allows from the position reached so far. A branch ends when the dice run out, or when the next die has no legal move.
3. **The rules of the whole roll.** Only the branches that use the most dice are legal; a branch that bears off the side's last checker counts as using every die, since the game is over. When the most is a single die of a non-double, only the branches that use the higher die are legal, if there are any.
4. **One play per position.** Branches that end in the same position, compared by their position key, are one play, written in its canonical form (below).

Two partial branches of one order that reach the same position with the same dice still to play can continue in exactly the same ways, so the search keeps only one of them as it goes. That saves most of the time a double would take, and changes nothing else. Every final position is built as a `Board`, whose invariants catch a lost or duplicated checker on the spot.

### The canonical play

Several move sequences can reach one position: with 6-5 from the opening, `13/7 7/2`, `13/8 8/2` and `8/2 13/8` all leave a checker on the 2-point instead of the 13. The generator keeps the greatest sequence, comparing sequences move by move, and each move by its starting point, then its die. The checker furthest from home moves first, and of two moves from one point the higher die comes first, so the play above is `13/7 7/2`, a hit belongs to the first checker that lands on the blot, and entering moves always come first. The plays are returned in the same order, greatest first.

The rule does not depend on how a generator searches, so the fast generator reproduces it exactly, and so does the legal-move graph, whose play ids number these plays in this order.

### Position keys

`position_key(board, side)` in `backgammon_engine.keys` returns GNU Backgammon's position key: for the side not on roll and then the side on roll, each of its points 1 to 24 and then its bar is written as one `1` bit per checker followed by a `0` bit; borne-off checkers are implied by the checker count. The bits are packed from the lowest bit of the first byte upwards, which gives 10 bytes for standard backgammon. The starting position's key is `e073f00130e073f00130`, and its base64 form is GNU Backgammon's Position ID `4HPwATDgc/ABMA`. The side order was confirmed with an asymmetric position, White's 3-1 opening with Black on roll, whose Position ID is `sGfwATDgc/ABMA`: the [Position and Match IDs](06-position-and-match-ids.md) page works through it and explains the codecs.

## The golden positions

Eight of the 61 goldens start from the opening position; the others are small, targeted positions, where the side to move keeps its spare checkers on its ace point (they cannot move while a checker is outside its home board) or in its tray when it is bearing off. Seven goldens have Black to move, and each fixture's description explains why its plays, and no others, are legal.

- **Verified by hand.** Each golden's plays were worked out by hand before the generator ran on it: list the legal moves of each die from every position reached, in both orders, apply the dice rules, and write each final position once.
- **Compared by position.** A generator passes a golden when its plays end in exactly the positions the expected plays end in, and there are as many of them. The unit tests pin down how each play is written.
- **Shared with the frontend.** The file uses the board fixture format, version 1, that the frontend's board parser reads; the golden fields (`rules` and `plays`) are optional fields that it ignores. `contracts/README.md` describes the format and how to add a golden.

## Properties

Hypothesis properties check both generators, the reference one and the fast one, over generated positions, at the size of the active profile (100 examples a property locally, 2,000 in CI and 100,000 at night). The positions are drawn so that every rule fires often: checkers on the bar, bearing off and coming home, lone runners facing closed points, and variants with 1 to 15 checkers a side.

- **Soundness:** every play is a sequence of legal moves, each legal where it is played, using dice of the roll.
- **Completeness:** any way of playing the roll that follows the dice rules ends where some play ends.
- **Maximal dice:** every play uses as many dice as a brute-force search finds possible, or bears off the last checker.
- **Higher die:** when a non-double allows one die at most, the plays are exactly the moves of the higher die, or of the lower one when the higher cannot move.
- **Bar first:** in every play, the entering moves come first, and no other checker moves while one is still on the bar.
- **Conservation and pip arithmetic:** every checker is still there after a play, borne off or hit ones included; the mover's pip count drops by the distance its moves cover, and the opponent's grows by the point of each hit.
- **One play per position:** the plays end in different positions.
- **Symmetry:** the other side gets the same plays on the flipped board, and the order of the two dice changes nothing.
