# Cube Strategy

The TD bots of the ladder decide the doubling cube with a `CubeStrategy` (BG-58, FR-304): from the cube's situation and the network's chances of the position, a strategy says whether the side on roll doubles and whether the side doubled takes. Money games follow Janowski's model of the cube, and matches follow the take points of a match equity table, with the Crawford and post-Crawford games and the dead cube handled. This page explains the port, the two models and their numbers, where the table comes from and under what licence, how the network's gammon chances are bounded, how a bot gets a strategy, how it was measured against the baseline rule, and what BG-59's ratings must know.

## The port

The strategy is a function of numbers, in the package `backgammon_ai.cube`, which imports the engine's types and nothing else: no numpy, no network, no match.

```python
class CubeStrategy(Protocol):
    def should_double(self, situation: CubeSituation, chances: Chances) -> bool: ...
    def should_take(self, situation: CubeSituation, chances: Chances) -> bool: ...
```

- **`Chances`** are the five outputs of the network for the side that decides, cubeless and before the roll: win, win a gammon (or a backgammon), win a backgammon, lose a gammon, lose a backgammon (see the [TD network](09-td-network.md)). For a double they are the roller's; for a take they are the taker's own, which are the doubler's `flipped()`. The network's `Probabilities` satisfies the `ChanceValues` protocol, so `Chances.of(probabilities)` reads them.
- **`CubeSituation`** holds the value the cube shows before any double, whether it is centred (a side that may double has the cube centred or owns it), the maximum, the match's length, each side's score, the Crawford status of the game and whether the match has the rule, and the Jacoby rule.
- **`CubePlayer`** (in `backgammon_ai.search`) is what a bot is given: it turns a decision request into a situation (`situation_of`), asks an evaluator for the chances, once for each cube decision, and puts the question to the strategy. A request that does not allow a double is answered with a roll without asking the network. `SearchPolicy(cube=...)` delegates `cube_action` and `respond_double` to it; without one it follows the baseline rule, as before.
- **`StandardStrategy`** asks `JanowskiStrategy` about a money game and `MatchStrategy` about a match. `td_policy(plies, cube_strategy=STANDARD_STRATEGY)` builds a TD bot with it; `cube_strategy=None` keeps the baseline rule.

Resignation answers are not part of it (ADR-012): `policy_decision` answers them before the policy is asked. Heuristic, PubEval, Random and the heuristic search bots keep the baseline rule.

## Money games: Janowski's model

Rick Janowski (1993) wrote the cubeful equity of a position as a mix of two equities, weighted by a **cube-life index** `x` from 0 to 1:

```text
E(p) = (1 - x) * dead(p) + x * live(p)
```

- the **dead-cube** equity is that of a game played out at today's stake: `p W - (1 - p) L`, where `p` is the chance of winning and `W` and `L` are the average points of a win and of a loss in cube units, gammons and backgammons included;
- the **live-cube** equity is that of a cube nobody ever loses a market on: the owner doubles at the last moment, when the other side is at its take point. With the cube owned it is the line from `-L` at `p = 0` to `+1` at the cash point `(L + 1) / (W + L + 1/2)`, and `+1` beyond; with the cube centred, the line between the two cash points.

The cube-life index is **0.68**, Janowski's value for typical positions (GNU Backgammon starts from 0.6 to 0.7). It is the same for every position: the network's chances do not say whether a position is a race, where the cube is more efficient, or a prime battle, where it is less.

The decisions, in units of the cube before the double:

- **take** when the taker's own equity, with the cube it owns at twice the value, is at least −1/2: a drop costs one point, a take plays for two;
- **double** when `min(1, -2 E_taker(1 - p))`, what the double is worth whether the other side takes or drops, is at least the equity of keeping the cube. A position too good to double, whose equity passes the 1 a drop would give, is played on for the gammon.

The numbers, worked by hand and pinned by the tests (`W` and `L` are 1 without gammons):

| | Dead cube, `x = 0` | Live cube, `x = 1` | `x = 0.68` |
|---|---|---|---|
| Take point, no gammons | 25% | 20% | 21.4% |
| Take point, `W = L = 1.5` (gammonish) | 33.3% | | 29.9% |
| First double point (centred cube), no gammons | 50% | 80% | 69.2% |
| Redouble point (owned cube), no gammons | 50% | 80% | 71.8% |
| Cash point (a double is dropped), no gammons | 75% | 80% | 78.6% |

- **Gammons** raise the take point (`(L - 1/2) / (W + L + x/2)`) and let a good position be played on.
- **The Jacoby rule**: gammons do not count while the cube is centred, so the equity of keeping a centred cube is worked out as if there were none. A gammonish position that is too good to double without the rule is a double with it, since the cube is what makes the gammon count.
- **The maximum**: a double to the highest value the cube may reach leaves the taker no redouble, so its cube is dead (`x = 0`) and its take point is 25%.

## Matches: the table and the lines

In a match a point is not worth a point. The **match equity table** gives the chance of winning the match from each score, and the strategy applies the same lines to those chances (MWC). With the chance `q` of winning the game and a cube `k` that the side owns:

- the **dead-cube** MWC is the table's value after each result, weighted by the chances: a win, a gammon or a backgammon at the cube's stake moves the score by `k`, `2k` or `3k`;
- the **live-cube** MWC is the line from the value of the average loss, at `q = 0`, to the value of cashing (winning `k` points when a redouble is dropped), at the cash point, one minus the take point of the other side's recube, which the same formula gives one doubling up. The recursion ends where the recube is dead: the owner needs no more than `k`, so one win takes it to the match, or the maximum would be passed;
- the **cubeful** MWC mixes the two with `x = 0.68`.

**Take** when the taker's cubeful MWC at twice the cube, owned by it, is at least the MWC of dropping; **double** when the double, whether taken (the complement of the taker's cubeful MWC) or dropped (cashing), is worth at least the cubeful MWC of keeping the cube.

| What the rules say | What the strategy does |
|---|---|
| The Crawford game | nobody doubles |
| One win at the cube's value takes the side to the match | it never doubles: a double could only help the opponent |
| A drop would give the doubler the match | the side doubled takes, whatever the odds |
| Double match point, and a 1-point match | the cube is dead: no double, and a double is taken |
| After the Crawford game, the trailer doubles | as soon as it has the better of it |
| After the Crawford game, a leader one away is doubled by a trailer two away | the leader takes at 50% exactly: dropping leaves the double match point |
| After the Crawford game, a trailer four away doubles | the leader takes from about 34%: a "free drop" below it |
| A match without the Crawford rule | every game with a side one away is valued as a post-Crawford game: the trailer may double at once |
| A match to more than 15 points | both scores are moved down together until the larger is 15 away, which keeps the difference |

At five away each with the cube centred the take point is 24.0% with a dead cube and 19.8% at `x = 0.68`, and the first double point is 71.8%; at three away each, 30.3% dead and 24.7% live; the take point at seven away is 21.4% and the first double point 69.1%, the money values, as a match this long should give.

### The table: Kazaross-XG2

The table is **Kazaross-XG2**, 1 to 15 away, with its post-Crawford column: Neil Kazaross rolled it out with eXtreme Gammon 2, whose default it is, and Tom Keith published it on Backgammon Galore (2013), with an introduction by Rick Janowski (`https://bkgm.com/articles/Keith/KazarossXG2MET/index.html`). It is data, in `backgammon_ai/cube/kazaross_xg2.py`: the abridged table in percent, and the trailer's post-Crawford chances.

- **Licence.** The page states none: no copyright notice and no terms of use. The numbers are results of play, which copyright does not cover; they are credited here and in the data file, and none of the page's text is copied. GNU Backgammon distributes the same numbers under the GPL; it was not consulted. Should the authors object, the table is one data file, and `MatchEquityTable` reads any other.
- **One correction.** The abridged page prints 57.6% for 3-away against 4-away, which disagrees with its mirror (42.9%) and with the page's unabridged table (.5715). The data uses 57.15. The constructor checks that mirrors add up to 100% within 0.25, which is how it was found.
- **Complementary.** A table rounded to 0.1% disagrees with itself by that much, so each entry is read as the mean of itself and its mirror's complement: a score and its mirror add up to one.
- **Crawford and post-Crawford.** The entries with a side one away are the Crawford game's. The games after it are post-Crawford and use the column (the trailer two away has 48.8%, three away 32.3%, the Crawford value of two away, which the tests use as a cross-check). The next game is post-Crawford when the current one is, or is the Crawford game.

## The network's gammons, bounded

The network's gammon outputs are the weakest of its five, and a cube decision hinges on them. `Chances.bounded()` cuts the tails before a strategy reads them: a gammon is at most **half** of the wins (or of the losses), and a backgammon at most **a quarter** of the gammons. On 1,396 turn starts of 30 greedy champion games, the gammons were on average 2% to 29% of the wins by the roller's winning chance, 20% in even positions, with outliers to 69% and 100% where the chances themselves are tiny; the backgammons were 9% to 36% of the gammons on average, with maxima of 100%.

## The arena's bots

`td-0ply`, `td-1ply` and `td-2ply` decide the cube by the strategy since BG-58. To measure it, the arena registers `td-0ply-baseline` and `td-1ply-baseline`, the same bots with the baseline rule (doubles only in a won race, takes unless a race is lost); there is no 2-ply baseline, since a 2-ply match takes minutes. In the arena's default, single money games without the cube, nobody is ever asked about the cube, so no earlier measurement changes.

## Measured against the baseline

The cube strategy against the same bot with the baseline rule (`td-0ply-baseline`, `td-1ply-baseline`), in the arena's duplicate-dice matches with the cube and in money games with the cube, first bot the strategy's, points with the 95% interval over the pairs. Every run is `uv run backgammon-arena FIRST SECOND ... --duplicate --seed S` with `VECLIB_MAXIMUM_THREADS=1`, with a seed no other run used:

| Run | Games or matches | Seed | Result for the strategy | 95% interval | Duration |
|---|---|---|---|---|---|
| `td-0ply td-0ply-baseline --length 5 --cube`, matches to 5 points | 4,000 matches (15,851 games) | 581 | 2,544 matches won (63.6%, 62.1% to 65.1%); **+0.272 points per match**; +1.309 game points per match | +0.251 to +0.293; +1.232 to +1.386 | 577 s |
| `td-1ply td-1ply-baseline --length 5 --cube`, matches to 5 points | 500 matches (2,020 games) | 582 | 314 matches won (62.8%, 58.5% to 66.9%); **+0.256 points per match**; +1.170 game points per match | +0.200 to +0.312; +0.955 to +1.385 | 2,080 s |
| `td-0ply td-0ply-baseline --cube --jacoby`, money games | 4,000 games | 583 | **+0.460 points per game**; 543 gammons won against 0 | +0.427 to +0.494 | 90 s |
| `td-0ply td-0ply-baseline --cube`, money games without the Jacoby rule | 4,000 games | 585 | **+0.503 points per game**; 559 gammons won against 0 | +0.468 to +0.537 | 60 s |
| `td-1ply td-1ply-baseline --cube --jacoby`, money games | 600 games | 584 | **+0.427 points per game**; 82 gammons won against 0 | +0.327 to +0.527 | 355 s |

The commands are, for the first row, `uv run backgammon-arena td-0ply td-0ply-baseline --length 5 --cube --matches 4000 --duplicate --seed 581`, and for the money rows `--cube --jacoby --games 4000` (or `--cube --games 4000`, or `td-1ply td-1ply-baseline --cube --jacoby --games 600`). The 1-ply match run's duration is inflated: `make check` ran beside it on the same laptop (a load average above 100).

- **The result is conclusive.** In every run the lower end of the interval is far above zero, so the strategy does not lose to the baseline with 95% confidence (the ticket's bar), and wins by a wide margin: in matches to 5 points, about 64 matches in 100 at 0 plies and 63 at 1 ply (+0.27 and +0.26 points per match); in money games, +0.43 to +0.50 points a game, with or without the Jacoby rule, at 0 and 1 ply. The 1-ply run is smaller, and its interval is wider, but it agrees with the 0-ply one.
- **Where the gain comes from.** The baseline doubles only in a won race and takes every double in contact, so it never wins a gammon in a game the strategy plays (0 against 543 in the first money run): the strategy doubles when ahead and is taken, and cashes gammons at twice the stake. The strategy wins fewer *games* in money play than the baseline (49.0% against 51.0%) and more *points*, as a cube player should.
- **What it does not show.** The baseline is a weak cube player, so this is a floor, not a measure of how good the strategy is: no other bot on the ladder uses the cube. The cube-life index (0.68) and the gammon bounds were not tuned on these runs (Q003); a stronger test would play the strategy against variants of itself, which is a later ticket's.
- **If it had lost,** the TD bots would have kept the baseline rule (`cube_strategy=None`) until the cause was found (spec BG-58, Q008).
- **Single games without the cube are unchanged**, since nobody is asked about the cube there: BG-56's strengths stand.

## How it is tested

- **The numbers.** The money take and double points above, the dead-cube take point at five away each read from the table, the take point of a leader after the Crawford game, the cases of the table of rules, and the table's structure (mirrors add up to one, the diagonal is even, nearer is never worse, the post-Crawford cross-check).
- **Invariants (Hypothesis).** A take is monotone in the taker's chances; a double the rules forbid (the Crawford game, a cube worth the rest of the match, a cube past the maximum) is never offered, over generated situations; a double that gives the doubler the match is always taken; the bounds keep chances consistent.
- **Against the engine.** A search bot with a cube player plays generated matches through the match decider with varied chances (every answer is checked against the request's options, and the decider checks the command again), and a seeded match sees doubles, no doubles, takes and drops.
- **The bots.** The TD policies decide as the strategy does on the champion's chances; the baseline bots decide as before; resignation answers are the baseline's; a pickled bot decides as the original.

## What BG-59 must know

- The TD bots double, take and drop in rating matches now: a rating run with the cube (`--cube`, and a `--length`) measures the strategy as well as the checker play, and a rating that wants checker play alone can use the `-baseline` bots or no cube.
- The strategy is deterministic: a seed gives the same matches, whatever the number of workers.
- A match of more than 15 points is played on the table's edge (the scores are moved down together): ratings are best taken in matches of 15 points or fewer.
- The cube life is one number, 0.68, and the network's gammons are bounded: both are parameters (`JanowskiStrategy(cube_life=...)`, `Chances.bounded`) a later ticket can change with a measurement of its own.
