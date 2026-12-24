# n-ply Search

The search is the M3 rung of the [bot ladder](03-bot-ladder.md): instead of judging each play by the position it leaves, as the [heuristic bot](05-heuristic.md) and [PubEval](06-pubeval.md) do, it also plays out what the opponent can roll and reply. It is expectiminimax over the 21 distinct rolls, to any depth, on top of an **evaluator**: a contract that values a position for its side on roll, which the heuristic's evaluation implements now and the M4 network will implement later. This page explains the contract and its scale, how the heuristic's score became such a value and why PubEval's cannot, the search itself, its speed, and the gate it passed: 1-ply beats 0-ply. The design is settled in the BG-47 spec, `.knowledge/artifacts/tickets/BG-47/spec.md`.

## Playing it

```bash
uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate
uv run backgammon-arena human heuristic-1ply
```

The first command is the gate; the second lets you play the 1-ply bot from the terminal (see the [arena](04-arena.md)). Two search bots are registered, both on the heuristic evaluator:

| Bot | Search | Typical decision |
|---|---|---|
| `heuristic-0ply` | the evaluator's greedy choice: the play whose position it values best | well under a millisecond |
| `heuristic-1ply` | one roll of the opponent ahead, with the top-8 filter | tens of milliseconds |

In code, the search lives in `backgammon_ai.search` and the evaluators in `backgammon_ai.evaluators`; the package root leaves them to their packages, as it does the arena:

```python
from backgammon_ai import policy_decision
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import SearchPolicy

bot = SearchPolicy(HeuristicEvaluator(), plies=1, top_k=8)
decision = policy_decision(bot, request)
```

## The evaluator contract

An `Evaluator` has one method: `evaluate(positions)` takes a sequence of `Position` values and returns one value per position, in order. A `Position` is a named tuple of the two sides' counts, each in its own numbering, the side on roll first: `Position(on_roll, opponent)`. It has no colour, so a position is the same whichever side is White.

Expectiminimax compares values of different positions, reached after different rolls, and of both sides, so every evaluator speaks one scale and one perspective:

- **The scale is the cubeless equity**: the points per game the side expects in a single money game without the cube, the arena's game, from −3 (it loses a backgammon) to +3 (it wins one). An evaluator that knows nothing of gammons stays between −1 and +1. Equity is linear in the chances of each result, so averaging it over the rolls gives exactly the equity of the position before the roll: the average the search takes.
- **The perspective is the side on roll's.** The value of a position for the other side is its negation, since what one side wins the other loses.
- **Positions are games in progress.** The search scores a finished game itself, exactly: +1, +2 or +3 for the side that bore off its last checker. The evaluator never sees one.

Evaluators are part of a policy's configuration, so, like policies, they must be picklable and keep no state (ADR-012). The M4 network fits the contract directly: its five outputs, the chances of each result, give the cubeless equity.

## The heuristic evaluator

### Why the heuristic's score could not simply be negated

BG-32's evaluation scores the side that has **just played**, its opponent about to roll: the race, the risk on its blots, its made points, its prime, its back checkers, the bar and its borne-off checkers. It is one-sided: of the opponent it sees only what the race and the bar show. The natural adapter, "the side on roll's value is minus the score of the side that has just played", plays exactly as the heuristic bot at 0 plies. At 1 ply it lost:

| Run, duplicate dice | Points per game for 1-ply | 95% interval |
|---|---|---|
| 100 games, seed 301 | −0.390 | −0.623 to −0.157 |
| 400 games, seed 302 | −0.305 | −0.415 to −0.195 |

The reason is where the search stops. After the opponent's reply, the side to move is the searcher, and the one-sided score at that leaf is the opponent's: the searcher's own points, prime and home board count only indirectly, so the search trades them away.

### The two-sided score

`position_score(position)` makes the score two-sided, in pips, for the side that has just played: its whole evaluation, minus the opponent's own terms, those that describe only the opponent's checkers (its made points, its prime, its back checkers, its borne-off checkers and, in a race, its bear-in). The race and the bar already count both sides with opposite signs, and the blots count for the side that has just played only, since its opponent rolls next. At the start both sides' terms are level, and the score is 0.

### The calibration

A score in pips is not an equity yet. The evaluator turns it into the chance that the side that has just played wins, fitted by logistic regression on 194,331 positions from 4,000 self-play games of its own 0-ply bot:

`P(win) = 1 / (1 + exp(-(score - 4.3) / 22.9))`

- **22.9 pips** (`SCALE`) is the scale: a lead of that many pips over the centre raises the chance from one half to about 0.73.
- **4.3 pips** (`ROLL_VALUE`) is the score at which the side that has just played wins half its games: its opponent is on roll, worth about half an average roll.

The fit's log loss is 0.490, against 0.693 for a coin, and its predictions follow the observed results across the range:

| Score, in pips | Positions | Won | Predicted |
|---|---|---|---|
| −264 to −51 | 19,433 | 6.0% | 3.9% |
| −51 to −30 | 19,433 | 12.2% | 13.0% |
| −30 to −15 | 19,433 | 21.6% | 23.8% |
| −15 to −4.5 | 19,433 | 31.4% | 35.4% |
| −4.5 to 4 | 19,433 | 43.3% | 45.3% |
| 4 to 12 | 19,433 | 54.4% | 54.0% |
| 12 to 23 | 19,433 | 66.3% | 63.5% |
| 23 to 37 | 19,433 | 78.0% | 74.9% |
| 37 to 57 | 19,433 | 87.8% | 85.9% |
| 57 to 264 | 19,434 | 94.1% | 95.5% |

The side on roll's equity is then `1 - 2 × P(win)`, computed as `tanh((4.3 - score) / 45.8)`. At the start it is +0.094: the side on roll is a slight favourite.

### The alternatives that were measured

Each alternative was fitted the same way and played at 1 ply against its own 0-ply play, over 400 duplicate-dice games on seed 301, never the gate's seed:

| Construction | Calibration log loss | 1-ply against 0-ply, points per game | 95% interval |
|---|---|---|---|
| one-sided score, negated | 0.527 | −0.305 (seed 302) | −0.415 to −0.195 |
| plain difference of both sides' scores | 0.519 | not played | |
| two-sided score, logistic (kept) | 0.498 | +0.158 | +0.044 to +0.271 |
| two-sided score, fitted to expected points with gammons | a least-squares fit | +0.083 | −0.032 to +0.197 |
| two-sided score, separate fits for contact and races | 0.548 and 0.152 | +0.125 | +0.016 to +0.234 |

The logistic fit on the two-sided score was the best calibrated and the strongest at 1 ply, with one curve for every position; it is kept. The log losses in this table come from heuristic self-play games, before the final fit on the evaluator's own games.

## PubEval's adapter

`PubEvalEvaluator` values a position from PubEval's score of the side that has just played: `tanh((12.1 - score) / 37.4)`, a decreasing function, so at 0 plies the search on it plays as `PubEvalPolicy`, except where a play breaks contact (the policy scores every play with the weights of the position before the roll, the adapter each position with its own).

PubEval's scores rank the plays of one roll, which is what it was fitted to do, but they say almost nothing about who wins across positions. On 126,246 positions of 2,000 PubEval self-play games, a logistic fit of the result on the score has a log loss of 0.691 (0.680 in contact), against 0.693 for a coin, and in races the score even falls as the chances of winning rise. Searching on it is therefore worse than useless: over 400 duplicate-dice games, PubEval's adapter at 1 ply lost 1.423 points per game to itself at 0 plies (interval −1.546 to −1.299). No search bot is built on it; the adapter serves the contract's tests and BG-48's benchmarks.

## The search

```mermaid
flowchart TD
    root["The side on roll and its dice"]
    plays["Each legal play: its 0-ply value"]
    filter["Top-k filter: the k best 0-ply values"]
    rolls["The opponent's 21 rolls, weighted 1/36 or 2/36"]
    replies["The opponent's best reply, searched n - 1 plies"]
    value["The play's value: minus the average"]
    best["The best value; the lowest play id among equals"]
    root --> plays
    plays --> filter
    filter --> rolls
    rolls --> replies
    replies --> value
    value --> best
```

`Expectiminimax(evaluator, top_k=8, variant=STANDARD)` values plays and positions; `SearchPolicy` plays its best value.

- **0 plies**: a play is worth minus the evaluator's value of the position it leads to, for the opponent then on roll. The search at 0 plies plays the evaluator's own greedy choice.
- **n plies**: a play is worth minus the value of its position for the opponent, which is the average over the opponent's 21 rolls of its best reply, searched `n - 1` plies deep. A double weighs 1/36 and any other roll 2/36; the weights are kept as whole numbers of the 36 ordered rolls and divided once, so they add up to exactly one.
- **Finished games** score their exact cubeless result at every depth, as the engine's `win_level` does: +1, +2 or +3 for the side that bears off its last checker.
- **The top-k filter**: at a node searched one ply or more, only the `top_k` plays with the best 0-ply values are searched, `top_k = 8` by default; the others are left out, since a value searched deeper cannot be compared with a 0-ply one. At 1 ply only the root is filtered; deeper, every node that is searched further is.
- **Ties** go to the lowest play id, the first in `legal_plays()` order, and the filter keeps, of equal 0-ply values, the lowest ids.

The search works on colour-free positions and asks the engine for the legal plays at every node, on a board that puts the side on roll on White: the rules are the same for both colours, so the search never writes a rule. The rolls are summed in one fixed order, from 1-1 to 6-6, so the same request gets the same play to the last bit in every process. The evaluator is called once per decision node, for every position its plays lead to: the batch-first contract used at its natural grain.

Cube decisions follow the baseline rule of the M2 policy bots until the M4 cube strategy, and resignation offers the rule every policy bot shares (see the [heuristic bot](05-heuristic.md) and the [agent contracts](01-agent-contracts.md)).

## Speed

A 1-ply decision searches the 8 best plays of the roll, each against the opponent's 21 rolls and every reply: 169 calls to the move generator, and a few thousand evaluations, each worth two of BG-32's. Measured on 2,433 decisions with a choice, from 60 games of the 0-ply bot (seed 2026), on a laptop shared with other jobs (load average 7 to 14):

| Search | Decisions | Median | 90th percentile | 99th percentile | Slowest |
|---|---|---|---|---|---|
| 0 plies, `heuristic-0ply` | 2,433 | 0.28 ms | | | 8.3 ms |
| 1 ply, `heuristic-1ply` | 2,433 | 64 ms | 188 ms | 310 ms | 674 ms |
| 1 ply, BG-32's crafted worst cases: 1-1 and 2-2 with 1,654 and 1,749 plays | 2 | | | | 0.17 and 0.19 s |
| 1 ply, twelve blots a side face to face: 1-1, 2-2 and 6-5 | 3 | | | | 0.08 to 0.20 s |
| 2 plies, five of the positions from games | 5 | 1.2 s | | | 25 s |

- **1 ply fits the deadline.** In the pool a bot's deadline is 5 s (ADR-012): the slowest 1-ply decision met, on a loaded machine, is seven times inside it. A root with many plays costs little, since only 8 of them are searched; what costs is an opponent with many replies to every roll. A test bounds a typical decision at 2.5 s, the best of three runs.
- **2 plies does not, yet.** It took from 0.04 s to 25 s: the search is plain Python, one evaluator call per node and no reuse of positions met twice. BG-48's batched evaluation, transposition table and time budget are what make it playable. The default depth of a search bot, and of a later server seat, is 1 ply.
- **The evaluation dominates.** Profiled over 150 of those decisions, BG-32's evaluation takes about four fifths of a 1-ply decision (it runs twice per position, once for each side) and the move generator about an eighth, the reverse of a game between greedy bots, where the move generator dominates. The profiler weighs pure Python more heavily, so the shares are indicative.
- **In the arena** the 1-ply bot plays about a game a second against the 0-ply bot, slower on a loaded machine: the gate's 1,000 games took 25 minutes.

## The gate

The milestone's gate: with duplicate dice, the search at 1 ply beats its own evaluator at 0 plies, the lower end of the points-per-game interval above zero. It ran once, on the final code, on seed 47, which no study had used:

```bash
uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate
```

```text
heuristic-1ply against heuristic-0ply: 1,000 games from seed 47.
Single money games without the cube; the players take turns at White.
Each pair of games has the same dice, with the sides swapped.

                Wins  Win rate  95% interval    Gammons  Backgammons  Points
heuristic-1ply   541     54.1%  51.0% to 57.2%       60           17     635
heuristic-0ply   459     45.9%  42.8% to 49.0%       82            6     553

Points per game for heuristic-1ply: +0.082, 95% interval +0.011 to +0.153.
Win-rate interval: Wilson score.
Points interval: normal approximation over 500 pairs.
```

The timing line, on standard error, read `1,000 games in 1506.9 s: 0.7 games per second.`: 25 minutes, at a load average of 7 to 15, as other jobs shared the machine.

- **Passed**: the lower end of the interval, +0.011, is above zero.
- **The margin is thin.** A confirming run of the same command on a fresh seed, 48, measured +0.068, with an interval from −0.001 to +0.137: the same advantage, just short of clearing zero on its own. The two runs together, 1,000 pairs, give +0.075 with an interval from +0.026 to +0.124 (computed from the two reports). The pairs vary by about 0.80 points each, so at this advantage one run of 1,000 games clears zero only about half the time, and about 2,400 games do so nine times in ten: the size for the next measurement, which BG-48's speed will make cheap.
- **Fewer gammons.** The 1-ply bot wins more games but fewer gammons, 60 against 82: its equity is a chance of winning, so once a game is won it no longer presses for a gammon, where the 0-ply bot, ordering plays by the raw score, keeps adding to its lead. Values that count gammons are the M4 network's.

## How it is tested

- **The roll table**: 21 rolls, each pair of faces once, doubles with one way and the others with two, weights that add up to exactly one, in a fixed order.
- **Positions**: children after moves, hits, bear-offs and the empty play; finished games at each level. Properties on drawn positions: every child holds the counts of the engine's `apply_play` board, and every finished game scores the engine's `win_level`.
- **The search**: 0-ply values and choices are the evaluator's; a hand-worked 1-ply position, where the opponent bears off with four rolls in 36, gives exactly −4/36 for every play; finished plays score exactly and the evaluator never sees a finished game; the filter keeps the k best 0-ply values; variants with fewer checkers; settings it refuses.
- **The brute force**: on drawn small positions, with every play searched, the 1-ply values equal those of a brute-force expectiminimax written for the test, over the 36 ordered rolls on the engine's own boards, within 1e-12, and the search's choice is one of its best plays.
- **The bot**: the classic opening points; on a hand-built position, the 1-ply bot avoids the two blots the 0-ply bot leaves in front of a checker that BG-32's shot model ignores while the opponent is on the bar; ties and the filter; the cube baseline and the resignation rule; a pickled copy and a spawned worker decide as the original; a typical 1-ply decision within a generous bound.
- **The evaluators**: the heuristic on counts equals the heuristic on the board; the two-sided score on hand-built positions and on drawn boards; the equity's calibration, order and perspective; PubEval's array equals the reference's, and at 0 plies its adapter plays as PubEval wherever no play breaks contact.
- **The arena**: both bots are registered and listed by `--help`, and a short duplicate run plays them.

## For the next tickets

- **BG-48** makes the search fast and checks it against `Expectiminimax`, which stays the reference: the same plays and the same values on generated positions. The batch can widen from one decision node to a chance node or a whole level; a transposition table can key on `Position`, which is hashable, and the plies left; a time budget can deepen one ply at a time. The evaluation is where the time goes, and the heuristic evaluator computes BG-32's terms in full for both sides, where it needs only the side on roll's own terms: the first saving to measure.
- **The M4 network** implements `Evaluator`: it returns the cubeless equity from its outputs, for the side on roll, and needs no change to the search.
