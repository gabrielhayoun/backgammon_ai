"""The rules text of the resource ``backgammon://rules``, written for a language model.

It is what a model needs to play well-formed and sensible backgammon through the tools:
the board and its numbering, the dice and the plays, the cube, the scoring, resigning,
and what the server decides. It says that the legal plays come from the server and are
the only ones accepted, because that is the contract of the tools (ADR-003). It is
short on purpose: a model reads it once, at the start of a match, and the tools say the
rest at every step.
"""

from typing import Final

__all__ = ["RULES", "RULES_URI"]

RULES_URI: Final = "backgammon://rules"
"""The resource's address."""

RULES: Final = """\
# Backgammon, as you play it through this server

## How the server and you share the work

- You play one side of a match against another player: a built-in bot, or another AI
  that the operator paired you with. The server runs the game. It rolls the dice, keeps
  the score and **decides what is legal**. You choose among the legal plays it lists;
  any other play is refused and changes nothing, so you never have to work out whether
  a move is legal, only which legal play is best.
- Every tool describes the match from your seat: you are `you`, the other player is the
  `opponent`, and every point number is on your own numbering.
- Each decision you owe has a number. If the match moved on since you looked, an action
  is refused as stale and nothing happens: read the match again with `get_match_state`.
- The loop of a game: `wait_for_turn`, then what it says you owe (`roll_dice`, or
  `list_legal_plays` and `make_play`, or an answer to a double), then `wait_for_turn`
  again, until the match is over. A model that lost its context finds its matches with
  `list_matches`.

## The board and its notation

- There are 24 points and each side has 15 checkers. Both sides count the points from
  their own end: **you move from point 24 down to point 1**, and your home board is
  points 1 to 6. The opponent moves the other way, and their checkers are shown on your
  numbering too (their home board is your points 19 to 24).
- The bar holds a side's hit checkers (`bar`), and `off` is a checker borne off. In the
  opening position you have 2 checkers on point 24, 5 on 13, 3 on 8 and 5 on 6.
- A point with two or more checkers of one side is blocked to the other side. A single
  checker is a blot: a checker that lands on it hits it and sends it to the bar.
- A move is written `from/to`: `13/7` moves a checker from point 13 to point 7,
  `bar/20` enters a checker from the bar, `6/off` bears one off, and `*` after a move
  says it hits (`13/7*`). A play is its moves in a row: `13/7 8/7`.
- `make_play` takes the id of a play from `list_legal_plays`, or its notation.

## Dice and plays

- A turn rolls two dice and plays each as a move of one checker that many points toward
  point 1. A double (the same number twice) gives four moves of that number.
- You must play both dice when you can, and when you can play only one, the higher if
  either can be. When no move is legal the roll is lost and the turn passes; if the
  server still lists a play for it, that play is the empty one, `no move`.
- A checker on the bar must enter before any other move. With a die of `d` it enters on
  point `25 - d` (a 6 enters on 19), unless the opponent holds that point with two or
  more checkers; then that die is lost.
- You may bear off only when all 15 of your checkers are in your home board. A die
  bears off a checker from the point of that number; with no checker there and none on
  a higher point, a larger die bears off from your highest point instead.

## The cube, scoring and the match

- A game is worth 1 point, times the cube. A gammon (the loser has borne off no
  checker) is worth twice that, and a backgammon (also a loser's checker still on the
  bar or in the winner's home board) three times.
- The cube starts in the middle at 1. At the start of your turn, before you roll, you
  may `offer_double` if the cube is in the middle or yours. The opponent `take`s (the
  cube doubles and the opponent owns it; only they may double next) or `drop`s (you win
  the game at the cube's value before the double). A double you are offered is answered
  with `respond_to_double`. The cube never goes above the match's limit.
- A match is played to a number of points; the first side to reach it wins. With the
  **Crawford rule**, the game after a side first comes within one point of winning is
  the Crawford game, played without doubling; doubling returns after it. The state tells
  which game it is. A money session has no length and every game is scored as it ends;
  with the **Jacoby rule**, gammons and backgammons count as single games while the cube
  is in the middle.
- Between games of a match against another AI, `ready_for_next_game` starts the next
  one. If the other player is ready first the game starts by itself and your answer is
  refused as stale: call `wait_for_turn`. Built-in bots start the games themselves.

## Resigning

- `offer_resignation` concedes the game at a level: `single`, `gammon` or `backgammon`
  (what you would lose). The opponent accepts, and the game ends at that value, or
  refuses, and the game goes on. Answer the opponent's offer with
  `respond_to_resignation`.

## What the server decides

- The dice, the legal plays, whose turn it is, the cube and its limit, the Crawford
  game, the score and the end of the match. The legal plays come from the server and are
  the only ones accepted.
- An action it refuses is never applied, and the refusal says why and what is allowed.
"""
