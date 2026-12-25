# Heuristic Bot

The heuristic bot is the first real bot of the [ladder](03-bot-ladder.md): `HeuristicPolicy` looks at the position after each legal play, scores it with a hand-written evaluation, and makes the best one. It is also the fallback of every agent: when a bot's policy misses its deadline in the [process pool](02-process-pool.md), or when the Claude opponent fails (BG-34), the heuristic bot decides, in-process, so it must be fast and always legal. This page explains the evaluation and its weights, how blots' shots are counted, the cube rule it shares with PubEval, its speed and its strength. The design is settled in the BG-32 spec, `.knowledge/artifacts/tickets/BG-32/spec.md`.

## Playing it

```bash
uv run backgammon-arena heuristic random --games 1000 --seed 1
uv run backgammon-arena human heuristic
```

The first command is the bot's gate (SM-07): it must win at least 90% of its games against Random. The second lets you play it from the terminal (see the [arena](04-arena.md)). In code, `HeuristicPolicy()` takes no configuration:

```python
from backgammon_ai import HeuristicPolicy, policy_decision

decision = policy_decision(HeuristicPolicy(), request)
```

In the server it is the Random bot's fallback and, since BG-63, a rung of the ladder that people choose in the bot picker of the play page (BG-68).

## The evaluation

The evaluation looks at a position from the side that has **just played**, its opponent about to roll, and estimates how well it stands **in pips of race**. Every term is measured in pips, so the weights compare directly: a made 5-point is worth 7 pips of race, and a blot costs its chance to be hit times what a hit would cost. `features(board, side)` returns the terms as a `Features` value, and their `total` is the score the bot maximises.

While the sides are in contact, that is while a hit or a block is still possible:

| Term | What it counts | Weight |
|---|---|---|
| `race` | the opponent's pip count minus the side's (a checker on the bar counts 25) | 1 per pip |
| `blots` | for each blot, its chance to be hit, `shots / 36`, times the pips its checker has travelled (`25 - point`) plus the cost of entering against the opponent's home board | minus that expected loss |
| `points` | each made point, two checkers or more, by its value (below) | 0 to 7 each |
| `prime` | the longest run of made points with an opposing checker behind it, by its length: 2 to 6 points are worth 1, 3, 6, 10 and 16 | 0 to 16 |
| `back` | each checker in the opponent's home board (the side's points 19 to 24) | minus 3 each |
| `bar` | each opposing checker on the bar, at the cost of entering against the side's home board; each of the side's own, at the cost of entering against the opponent's | plus or minus |
| `borne_off` | each checker borne off | plus 2 each |

Once the sides have passed each other, nothing can be hit or blocked, and only the race matters:

| Term | What it counts | Weight |
|---|---|---|
| `race` | as above | 1 per pip |
| `borne_off` | as above | plus 2 each |
| `bear_in` | the Keith count's wastage (below), and each checker still outside the home board | minus 1 per pip, minus 1 per checker |

Why these terms:

- **The race is the unit.** Every play moves the same number of pips, except when it hits (the opposing checker goes back to the bar) or bears off with a bigger die than needed. A hit is therefore worth the pips the opposing checker loses, plus what entering will cost it.
- **A blot costs what a hit takes.** The checker's travelled pips, and the turns it may lose entering against the opponent's board. There is no separate "tempo" constant: a version with one played worse (see below).
- **Points block and contain.** Home points stop hit checkers from entering, the 5-point most of all; with the bar point and the 4- and 8-points they build primes. Anchors give the side's back checkers a landing spot, the advanced ones most.
- **A prime traps only what is behind it**, so it counts only with an opposing checker behind it.
- **Back checkers are the hardest to bring home.** The penalty makes the bot escape them before they are trapped; it was the largest single gain when the weights were checked.
- **In a race, only speed counts.** The bot then bears checkers off when it can, fills its 4-, 5- and 6-points, and brings its last checkers home before moving inside.

### Point values

| Points | 1 | 2 | 3 | 4 | 5 | 6 | 7 (bar) | 8 | 9 | 10 | 11 | 12 to 17 | 18 | 19 | 20 | 21 | 22 to 24 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Pips | 1 | 2 | 3 | 5 | 7 | 6 | 5 | 3 | 2 | 1 | 1 | 0 | 2 | 2 | 4 | 3 | 1 |

Points 19 to 24 are anchors in the opponent's home board: its 6- to 1-points.

### Entering from the bar

With `k` of the six entry points closed, a roll fails to enter with probability `p = (k/6)²`, and the checker expects to miss `p / (1 - p)` turns, each worth an average roll of 49/6 ≈ 8.17 pips. A closed board holds a checker until a point opens: it counts three average rolls.

| Closed points | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| Entry cost, in pips | 0 | 0.2 | 1.0 | 2.7 | 6.5 | 18.6 | 24.5 |

### Shots

`shots(board, side, point)` counts the rolls, out of 36, with which the opponent can hit a blot before the side moves again:

- an opposing checker hits a blot it reaches with **one die** (a direct shot);
- or with **both dice** of a non-double, landing first, after either die, on a point that does not hold two or more of the side's checkers;
- or with a **double**, landing on an open point after each step, up to four steps;
- a roll counts once, however many checkers it lets hit, and a non-double counts twice, once for each order of its dice.

From one shooter, with every point open, this is the standard table that players use at the board:

| Distance | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 15, 16, 18, 20, 24 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Shots | 11 | 12 | 14 | 15 | 15 | 17 | 6 | 6 | 5 | 3 | 2 | 3 | 1 |

While the opponent has a checker **on the bar**, only its checkers on the bar shoot, entering from the edge of the board: the others must wait until the bar is empty. Against a closed board nothing enters, so nothing is hit, and the bot can bear in and leave blots safely. The rule is an approximation: with one checker on the bar the other die can still hit after the entry, and with two on the bar the dice cannot combine. Played against a model that counts every checker as a shooter, it scored better.

The ways to hit are precomputed per distance as bit masks, one bit per roll, and one bit per landing point that must be open, so counting a blot's shots costs a few dozen integer operations.

## Choosing a play

For each legal play, in the order of `legal_plays()`, the bot copies both sides' counts, applies the play's moves (a checker leaves its point for another; a hit sends the opposing checker to its bar), and evaluates the result. The first play with the highest total wins: **among equal totals, the lowest play id**. The plays come from the request, so no rule is checked again; a property test checks that the counts it works on are exactly the boards the engine's `apply_play` returns, and that it picks the first highest total.

It keeps no state and has no configuration (`__slots__ = ()`), so a pickled copy in a worker decides exactly as the original, and the same request always gets the same play.

## How the weights were checked

The weights come from the principles above and from simple probabilities (the shot table, the chance to dance). Each was then checked in the arena by playing the evaluation against a copy with one weight changed, over 2,000 games with duplicate dice, never against Random and never on the gate's seed. A change was kept only when the 95% interval of the points per game was clear of zero, and only when it made sense in backgammon terms:

- dropping a separate hit "tempo" of 4 pips from the blot cost gained 0.12 points per game;
- a back-checker penalty of 2 pips gained 0.06, and 3 pips another 0.04; more made no difference;
- halving the point values, or multiplying them by 1.5, lost 0.05; doubling the prime values lost 0.03; multiplying the blot risk by 1.25 lost 0.06;
- removing the borne-off value lost 0.04, and counting every checker as a shooter while one is on the bar lost 0.05;
- a penalty for stacks, other costs for a closed board, and the crossover cost made no measurable difference; the crossover cost stays as a principle of the bear-in.

## The baseline cube rule

No built-in bot can estimate winning and gammon chances before the TD network (M4), so the M2 policy bots, Heuristic and PubEval, share one baseline cube rule until the network's `CubeStrategy` replaces it. It lives in `backgammon_ai.policies.cube_baseline`: `baseline_cube_action(request)` and `baseline_double_response(request)`.

**Doubling**, by the side on roll, when the cube may be turned:

1. In a match, never when a single win at the current cube already gives the side the match: a double could only help the opponent.
2. In a match, at once when a single win already gives the opponent the match, as for the trailer after the Crawford game: the double costs nothing.
3. Otherwise only in a pure race, by the Keith count: double when the roller's count plus a seventh exceeds the opponent's by at most 4 pips; redouble, with the cube already its own, by at most 3.

**Answering a double:**

1. In a match, take when a drop would give the doubler the match.
2. In contact, take: the bot never gives up a game it could still win.
3. In a pure race, take when the doubler's count plus a seventh exceeds the taker's by at least 2 pips; drop otherwise.

The **Keith count** (Tom Keith, 2004) is the pip count plus its wastage: 2 pips for each checker beyond the first on the 1-point, 1 for each beyond the first on the 2-point, 1 for each beyond the third on the 3-point, and 1 for each of the 4-, 5- and 6-points that is empty (`keith_count` and `wastage` in `backgammon_ai.policies.race`). Its margins are money-play rules; the bot keeps them in matches too, where only the three match rules above change the answer.

The arena plays without the cube, so the rule is tested on hand-built positions: inside and outside each margin, in contact, at the match scores that trigger each match rule, and in money sessions with and without the Jacoby rule.

## Resignations

Like every policy bot, the heuristic bot answers resignation offers by the shared rule of the [agent contracts](01-agent-contracts.md): it accepts an offer worth at least the most it could still win by playing on. It never offers to resign.

## Speed

A decision evaluates every legal play, so its time grows with their number. In random games a roll has 10 legal plays at the median, 40 at the 90th percentile and 130 at the 99th, rarely more than a few hundred; a double played in a crafted, spread position has up to about 1,850. Measured on a laptop shared with other jobs (load average 8 to 10):

| Positions | Decisions | Median | 99th percentile | Slowest |
|---|---|---|---|---|
| From 100 random games | 8,436 | 0.20 ms | 2.1 ms | 7.9 ms |
| Crafted, in contact: 1-1, 2-2 and 3-3 with 1,654 to 1,842 plays, 15 blots facing 9 shooters | 3 | | | 41 to 51 ms |
| Crafted, in a race: the same doubles with 1,654 to 1,828 plays | 3 | | | 13 to 15 ms |

In the pool, a bot's deadline is 5 s, a hundred times the slowest case. As a fallback, the bot decides on the server's event loop, where every millisecond delays every match: typically a fraction of a millisecond, and a twentieth of a second in the worst position found. A test bounds the crafted worst case at 2.5 s, half the deadline, with the best of three runs, so that a busy machine cannot make it fail.

## Strength

`uv run backgammon-arena heuristic random --games 1000 --seed 1`:

```text
heuristic against random: 1,000 games from seed 1.
Single money games without the cube; the players take turns at White.
Each game has its own dice.

           Wins  Win rate  95% interval    Gammons  Backgammons  Points
heuristic   998     99.8%  99.3% to 99.9%      366          522   2,408
random        2      0.2%  0.1% to 0.7%          0            0       2

Points per game for heuristic: +2.406, 95% interval +2.363 to +2.449.
Win-rate interval: Wilson score.
Points interval: normal approximation over 1,000 games.
```

The gate asks for 90%. Random is a weak yardstick: every variant of the evaluation beat it, which is why the weights were checked against each other instead. PubEval (BG-33) records its own results against the heuristic bot.

The bot looks one play ahead and no further. It plays safe rather than flexible, preferring a play that leaves no blot to one that builds, and it knows nothing of gammons or match scores in its checker play; the n-ply search (M3) and the TD network (M4) are the rungs that fix that.

## How it is tested

- **The race measures**: contact in each configuration and its symmetry; each wastage adjustment alone and together; the Keith count of known boards.
- **The shot model**: the standard table, one shooter at each distance from 1 to 24; made points that block indirect shots; two shooters that share rolls; the bar rule; a closed board; points that are not blots.
- **The terms**: each one on hand-built positions, with the documented weights; the race and contact modes; the total. Properties on drawn boards: the signs, the modes, the race against the engine's pip count, and the same evaluation for a board and its flipped copy.
- **The choices**: the classic openings (3-1, 4-2, 6-1 and 5-3 make points; 6-5 runs), making a point on an opposing blot, covering blots rather than leaving shots, bearing off rather than moving inside, bringing the last checker home, the tie-break, a single play and the empty play. Properties on drawn positions: the bot always names one of the plays, answers the same way twice, and plays the first play that `features` scores highest on the engine's own boards.
- **The cube rule** on hand-built races and match scores; resignations through `policy_decision`.
- **Integration**: a 50-game arena run through `main`, the same report twice; the same decisions in-process and in a spawned worker; matches against Random and against itself that always end; the server's Random bot falling back to the heuristic bot; the worst-case timing.
