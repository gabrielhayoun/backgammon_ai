# PubEval

PubEval is the evaluation function that Gerald Tesauro published in 1993 so that backgammon programmers could measure their programs against one common opponent: simple, quick, and of intermediate strength. It is a linear function of the board: 122 inputs that describe the checkers on each point, weighted by one of two published sets of weights, one for races and one for positions with contact. `PubEvalPolicy` plays the legal play whose resulting position PubEval scores highest. Every later rung of the [bot ladder](03-bot-ladder.md) is measured against it, the TD network of M4 first. This page explains where it comes from, how a position becomes its inputs, how a play is chosen, how the code is checked against the reference, and how fast and how strong the bot is.

## Where it comes from

- Tesauro posted PubEval to the rec.games.backgammon newsgroup on 11 February 1993, under the subject "FTPable benchmark evaluation function": a C file, `pubeval.c`, and two weight files, `WT.race` and `WT.cntc`. He described "a simple linear function of the raw board information (number of checkers at each location)" that plays "at a decent intermediate level except for a few glaring defects (e.g. it doesn't understand blot safety)", and reported that it won 57% of its games against Sun's gammontool and 75% against the Unix programs backgammon and btlgammon.
- He also warned that "the evaluation function can only be used for move selection, not doubling decisions".
- The reference used here is the original set of files, dated 10 February 1993, in Tesauro's distribution directory at Carnegie Mellon University, which the posting names. It was checked against the copy of the posting in the newsgroup's archive at Backgammon Galore (bkgm.com): the weights are the same, number for number, and the C code differs only in its spacing.
- The weights ship verbatim, as the published text, in `backend/ai/src/backgammon_ai/policies/pubeval_weights.py`. Tesauro provided PubEval "as a public service to the backgammon programming community"; it is in the public domain, and the project's README credits him.

## The position the reference sees

The reference reads a position as an array of 28 counts, `pos[]`, from the point of view of the side to play, which its comments call the computer. The engine already counts each side's checkers in that side's own numbering, from its 24-point down to its 1-point, so the array needs no renumbering. With `mine = board.counts(side)` and `theirs = board.counts(side.opponent)`:

| Slot | Holds | From the engine's board |
|---|---|---|
| 1 to 24 | point `p` of the side to play: its checkers as a positive count, the opponent's as a negative one | `mine[p] − theirs[25 − p]` |
| 25 | the side's checkers on the bar | `mine[25]` |
| 0 | the opponent's checkers on the bar, negative | `−theirs[25]` |
| 26 | the side's checkers borne off | `mine[0]` |
| 27 | the opponent's checkers borne off, negative | `−theirs[0]` |

`pubeval_position(board, side)` returns this array, as a tuple.

## The 122 inputs

`pubeval_inputs(position)` sets the inputs as the reference's `setx()` does. Each point has five, from the side's 24-point (inputs 0 to 4) down to its 1-point (inputs 115 to 119). With `n` the point's count:

| Input of the point | Set when | Value |
|---|---|---|
| first | `n = −1`: an opponent's blot | 1 |
| second | `n = 1`: a blot of the side's | 1 |
| third | `n ≥ 2`: a point made | 1 |
| fourth | `n = 3` | 1 |
| fifth | `n ≥ 4`: a stack | `(n − 3) / 2` |

Input 120 is half the number of the opponent's checkers on the bar, and input 121 the side's checkers borne off, in fifteenths. Nothing else counts: not the opponent's made points, not the side's own checkers on the bar, not the opponent's borne-off checkers.

At the start, seven inputs are set: the third of the 24-point; the third and the fifth (1, for the two checkers past the third) of the 13-point; the third and the fourth of the 8-point; the third and the fifth of the 6-point.

## Choosing a play

```mermaid
flowchart LR
    request["Request to play: board, side, legal plays"]
    before["pos[] before the move"]
    race{"A race?"}
    weights["Race weights or contact weights"]
    after["pos[] after each play"]
    inputs["122 inputs"]
    score["Score: dot product, or 99,999,999 when all 15 are off"]
    best["Highest score; the lowest play id among equals"]
    request --> before
    before --> race
    race --> weights
    before --> after
    after --> inputs
    inputs --> score
    weights --> score
    score --> best
```

1. **Race or contact.** The reference uses its race weights when the position *before* the move is a race, and its contact weights otherwise. A race is a position without contact: every checker of the side to play, its bar included, has passed every checker of the opponent, the opponent's bar included (`is_race`). The choice holds for every play of the roll, even for a play that breaks contact.
2. **Scores.** `play_scores(board, side, plays)` scores the position after each legal play with `pubeval_score`: the dot product of its inputs with the chosen weights, or 99,999,999, the reference's "best possible move", once all 15 of the side's checkers are off. The position after a play is the array before it with the play's moves applied, the engine's hit flags sending blots to the bar. The engine's own `apply_play` gives the same scores, about ten times more slowly, because it checks every move again and builds a board after each one.
3. **The best play.** `PubEvalPolicy` plays the highest score; among equal scores, the lowest play id, which is the first in `legal_plays()` order.

From the start, it makes a point with 3-1 (8/5 6/5), 4-2 (8/4 6/4), 6-1 (13/7 8/7) and 5-3 (8/3 6/3), and runs a back checker with 6-5 (24/13), 6-4, 6-3 and 6-2.

## The cube and resignations

PubEval cannot judge the cube. Until the cube strategy of M4, it follows the baseline rule of the M2 policy bots, in `backgammon_ai.policies.cube_baseline`: the rule the heuristic bot's spec settles. In a match it never doubles when a win already gives the match and doubles at once when the opponent's would; otherwise it doubles only a won race and drops only a lost one, by the Keith count (see the [heuristic bot](05-heuristic.md)). Resignation offers are answered by the rule every policy bot shares (see the [agent contracts](01-agent-contracts.md)); PubEval never offers to resign.

## Matching the reference

- **Reference vectors.** The C code was compiled outside the repository, in single precision and without fused multiply-adds, with a small driver that prints what `pubeval()` returns and what `setx()` sets. A generator, which never imports the code under test, converted positions from the engine's boards to `pos[]` from the reference's comments, ran the compiled reference on them, and wrote `backend/ai/tests/pubeval_vectors.json`:
  - 136 positions, with both scores and their inputs: the opening from each side, contact, both bars, races, bear-offs from each side, all 15 off, stacks of every height, positions met in random games and random boards;
  - 116 requests to play, with the score of every legal play (2,658 plays) and the play the reference picks: every roll from the start, three rolls on each hand-built position still in play, and positions met in random games.

  Black is the side to play in 66 of the positions and 41 of the requests.

  Together they make every input non-zero and give each weight set 122 independent scored positions, so the scores determine every one of the 244 weights.
- **Precision.** The reference computes in single precision; the code computes the same function in double precision, with `math.sumprod`. Inputs agree within 3e-8 and scores within 3.1e-6; the tests allow 1e-7 for an input and a millionth of a score (1e-5 near zero). Choices must be identical, and are: in every reference request, the best play leads the next by at least 0.015.

## Speed

On 3,479 requests met in 40 random games (24 legal plays each on average, 518 at most), a decision takes 74 µs on average and 44 µs at the median; the largest took 1.5 ms. Generating the legal plays of the same requests takes 41 µs each, and the arena generates them three times a turn. These were measured on a laptop at a load average of about 5.5.

- **No numpy.** A vectorised numpy version of the encoder and the dot product took 40 µs per decision where the pure-Python prototype took 63 µs: about 5% of an arena game against Random, not worth a compiled dependency. numpy arrives with the TD network (M4), whose matrix products need it.
- **No board per play.** Building each resulting board with `apply_play` made a decision take 640 µs instead of 63 µs.

## Strength

```bash
uv run backgammon-arena pubeval random --games 1000 --seed 1
```

```text
pubeval against random: 1,000 games from seed 1.
Single money games without the cube; the players take turns at White.
Each game has its own dice.

         Wins  Win rate  95% interval    Gammons  Backgammons  Points
pubeval   994     99.4%  98.7% to 99.7%      320          597   2,508
random      6      0.6%  0.3% to 1.3%          0            0       6

Points per game for pubeval: +2.502, 95% interval +2.459 to +2.545.
Win-rate interval: Wilson score.
Points interval: normal approximation over 1,000 games.
```

| Run (seed 1, 1,000 games) | PubEval's wins | 95% interval | Points per game | 95% interval |
|---|---|---|---|---|
| independent dice | 994 (99.4%) | 98.7% to 99.7% | +2.502 | +2.459 to +2.545 |
| `--duplicate` | 994 (99.4%) | 98.7% to 99.7% | +2.460 | +2.416 to +2.504, over 500 pairs |

The ladder's gate, "PubEval beats Random with 95% confidence", passes by far: the lower end of the win-rate interval is 98.7%. Most wins are gammons or backgammons, since the random bot leaves checkers behind. Each run took about 11 s (about 93 games per second) at a load average of about 6: PubEval's games against Random last 56 rolls on average, where two random bots need 97. The run against the heuristic bot follows when BG-32 lands: `uv run backgammon-arena pubeval heuristic --games 1000 --seed 1 --duplicate`.

## How it is tested

- **The weights**: 122 in each set; the first, the last and spot values against the published ones; the race set's opponent-blot and opponent-bar weights are all zero, as published.
- **The reference vectors**: every position's inputs, both scores and race flag; every request's play scores and choice, by id and by notation.
- **By hand**: the start's array from each side, the bars and the trays, each count's five inputs, the last two inputs, races and contact (a checker on either bar, checkers face to face, a side with nothing left to move), and a play that breaks contact.
- **Properties** on drawn positions and rolls: the scores equal those of the engine's `apply_play` boards, exactly; a flipped board seen by the other side gives the same array, whose counts add up to each side's checkers; the policy's choice is a legal play id, the first of the highest scores, and the same on a second call, from a fresh policy and from a pickled copy.
- **The contract**: its cube answers are the shared baseline's; it answers resignations by the shared rule; a single play is play 0; a spawned worker of a `PolicyPool` decides as the policy does in-process.
- **The arena**: `pubeval` is registered and listed by `--help`; short runs through the command line, also with duplicate dice; 50 games against Random in the regular suite, whose win-rate interval starts above 50%.
