# n-ply Search

The search is the M3 rung of the [bot ladder](03-bot-ladder.md): instead of judging each play by the position it leaves, as the [heuristic bot](05-heuristic.md) and [PubEval](06-pubeval.md) do, it also plays out what the opponent can roll and reply. It is expectiminimax over the 21 distinct rolls, to any depth, on top of an **evaluator**: a contract that values a position for its side on roll, which the heuristic's evaluation implements, and the M4 [TD network](09-td-network.md) too. This page explains the contract and its scale, how the heuristic's score became such a value and why PubEval's cannot, the search itself, the fast search the bots play with (batches, a transposition table and a time budget), its speed, the gate it passed (1-ply beats 0-ply) and the same search on the TD champion (BG-56). The design is settled in the BG-47 and BG-48 specs, `.knowledge/artifacts/tickets/BG-47/spec.md` and `.knowledge/artifacts/tickets/BG-48/spec.md`.

## Playing it

```bash
uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate
uv run backgammon-arena human heuristic-1ply
```

The first command is the gate; the second lets you play the 1-ply bot from the terminal (see the [arena](04-arena.md)). Six search bots are registered: three on the heuristic evaluator and, since BG-56, three on the committed TD champion, each at a fixed depth so that a seed always gives the same games. The times of the TD bots are the benchmark's below (a median, and the slowest of the benchmark's decisions):

| Bot | Search | Typical decision |
|---|---|---|
| `heuristic-0ply` | the evaluator's greedy choice: the play whose position it values best | well under a millisecond |
| `heuristic-1ply` | one roll of the opponent ahead, with the top-8 filter | tens of milliseconds |
| `heuristic-2ply` | two rolls ahead, the opponent's and its own, with the top-4 filter (BG-48) | about a second; several in the slowest positions |
| `td-0ply` | the champion's greedy choice: the play whose position the network values best | well under a millisecond; 0.5 ms at most |
| `td-1ply` | one roll of the opponent ahead, with the top-8 filter | about 8 ms; 59 ms at most |
| `td-2ply` | two rolls ahead with the top-4 filter | about 0.4 to 0.7 s; 1.9 s at most, and 0.7 to 1.4 s on five fixed positions |

In code, the search lives in `backgammon_ai.search` and the evaluators in `backgammon_ai.evaluators`; the package root leaves them to their packages, as it does the arena:

```python
from backgammon_ai import policy_decision
from backgammon_ai.evaluators import HeuristicEvaluator
from backgammon_ai.search import SearchPolicy

bot = SearchPolicy(HeuristicEvaluator(), plies=1, top_k=8)
decision = policy_decision(bot, request)

# A server seat: 2 plies when they complete in 4 s, else the deepest search completed
seat = SearchPolicy(HeuristicEvaluator(), plies=2, top_k=4, budget=4.0)

# The same on the committed champion: the bots `td-1ply` and, for a server seat, `td-2ply`
from backgammon_ai.td import DEADLINE_BUDGET, td_policy

bot = td_policy(1)
seat = td_policy(2, top_k=4, budget=DEADLINE_BUDGET)
```

## The evaluator contract

An `Evaluator` has one method: `evaluate(positions)` takes a sequence of `Position` values and returns one value per position, in order. A `Position` is a named tuple of the two sides' counts, each in its own numbering, the side on roll first: `Position(on_roll, opponent)`. It has no colour, so a position is the same whichever side is White.

Expectiminimax compares values of different positions, reached after different rolls, and of both sides, so every evaluator speaks one scale and one perspective:

- **The scale is the cubeless equity**: the points per game the side expects in a single money game without the cube, the arena's game, from −3 (it loses a backgammon) to +3 (it wins one). An evaluator that knows nothing of gammons stays between −1 and +1. Equity is linear in the chances of each result, so averaging it over the rolls gives exactly the equity of the position before the roll: the average the search takes.
- **The perspective is the side on roll's.** The value of a position for the other side is its negation, since what one side wins the other loses.
- **Positions are games in progress.** The search scores a finished game itself, exactly: +1, +2 or +3 for the side that bore off its last checker. The evaluator never sees one.

Evaluators are part of a policy's configuration, so, like policies, they must be picklable and keep no state (ADR-012). The M4 network fits the contract directly: its five outputs, the chances of each result, give the cubeless equity (see the [TD network](09-td-network.md)).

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

### What a score costs

The score needs the whole evaluation of the side that has just played, but of the side on roll only its own terms. Since BG-48, `own_terms_from_counts` computes those alone, without the blots, the bar and the race, and the pip count adds its products in C (`math.sumprod`) instead of a generator expression, which a profile had found to be the evaluation's costliest line. On 77,550 positions met by 1-ply searches a score fell from 10.9 µs to 5.7 µs, with every value unchanged to the last bit: a property checks it on drawn boards.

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

The search works on colour-free positions and asks the engine for the legal plays at every node, on a board that puts the side on roll on White: the rules are the same for both colours, so the search never writes a rule. The rolls are summed in one fixed order, from 1-1 to 6-6, so the same request gets the same play to the last bit in every process. This is the reference search, `Expectiminimax`, written to be plainly right: one recursion, and one evaluator call per decision node, for every position its plays lead to. The bots play with the fast search below, which gives the same values sooner.

Cube decisions follow the baseline rule of the M2 policy bots, unless the bot is given a `CubePlayer`, which asks an evaluator for the position's chances and a `CubeStrategy` for the answer (BG-58: the TD bots have one; see the [cube strategy](14-cube-strategy.md)), and resignation offers the rule every policy bot shares (see the [heuristic bot](05-heuristic.md) and the [agent contracts](01-agent-contracts.md)).

## The fast search

`FastExpectiminimax(evaluator, top_k=8, variant=STANDARD, clock=time.perf_counter)` has the reference's two methods, `play_values` and `position_value`, and gives their values: the same recursion over the same rolls, the same filter, the same exact scores for finished games and the same ties. `SearchPolicy` searches with it. What changes is how it does the work (BG-48).

### Batches

The reference asks the evaluator once per decision node: one roll's plays, a few dozen positions. The fast search asks once per chance node: when it values a position, it lists the plays of all 21 rolls, values all their children in one call, and only then takes each roll's best. A 1-ply decision makes 1 + 8 calls (the root, then each of the 8 plays searched) instead of 1 + 8 × 21, of about 300 positions each. The heuristic evaluator, which values each position in Python, gains nothing from the size of a batch; a vectorised one, such as the M4 network, values hundreds of positions in about the time it takes for a few. A batch never holds the same position twice: on a 1-ply decision, one position in ten is reached by two rolls of the same chance node, as 4-1 and 3-2 both play 13/8.

### The transposition table

`TranspositionTable` keeps the values the search has worked out, so that a position reached again in the same decision is not searched again:

- **The key** is the position, seen by its side on roll, and the plies left: the side on roll's 26 counts, the opponent's 26, then the plies, as 53 bytes (`table_key`). The side on roll is part of the position, and a position's value depends on nothing else for one search's evaluator, filter and variant.
- **The bound** is 131,072 entries (`DEFAULT_TABLE_SIZE`), about 21 MB at most; keys made of tuples would take four times as much.
- **The eviction** is by generations: new entries go into a current generation of half the capacity; when it is full it becomes the old generation, and the previous old one is dropped whole. An entry found in the old generation is copied into the current one, so the values still in use survive.

Every value in the table is exact, so the table changes the speed, never a value or a choice: the differential properties run with tables of 2, 64 and 131,072 entries. The bot makes a new table for each decision and keeps none between them, as a policy must (ADR-012). At 1 ply the table finds nothing that a chance node's own deduplication has not. At 2 plies it answers about one lookup in eight, since the opponent's replies to different rolls often reach the same position, and two orders of the same plays the same leaf; it saves a fifth of the evaluations:

| Table, on 49 two-ply decisions with the top-4 filter | Positions evaluated per decision | Hit rate |
|---|---|---|
| 2 entries: none kept | 116,456 | 0% |
| 16,384 entries | 104,753 | 2.8% |
| 131,072 entries, the default | 93,418 | 12.9% |
| 1,048,576 entries | 91,197 | 15.2% |

### The time budget

`deepen(position, plays, plies=..., budget=...)` searches 0 plies, then 1, and so on, and answers with the deepest search it completed, as a `Deepening(plies, values)`:

- the clock is read at the start, then at each chance node searched; a deeper search that finds the budget spent is abandoned, so the answer comes at most one chance node late, which is milliseconds at 2 plies;
- 0 plies always completes, without reading the clock, so there is always an answer;
- the depths share one table, so each starts from the values of the one before: the 2-ply search finds there every 0-ply value the 1-ply search computed;
- the clock is injected (`clock=`, `time.perf_counter` by default), so the tests run the budget on a clock that ticks a second a reading.

`SearchPolicy(..., budget=None)` searches its fixed depth, as the arena needs: a time-bounded search depends on the machine's speed, so it is not reproducible. A server seat sets `budget` below its agent's deadline, with a margin for the pool, since the budget runs from the start of the search and not from the request. A test checks that a 2-ply bot with a 0.25 s budget answers a 40-play position through a real pool within a 2 s deadline, with no fallback; that position takes seconds at 2 plies.

### Checked against the reference

As the fast move generator is checked against the reference one, the fast search is checked against `Expectiminimax`. On drawn small positions at 0, 1 and 2 plies, with filters of 1 to 8 and both test evaluators, and on any drawn position at 1 ply, its values are within 1e-12 of the reference's and it chooses the same play. With evaluators that value a position the same in any batch, as all here do, the values are equal to the last bit; the benchmark checks it again on every decision it times at 1 ply.

## Speed

A 1-ply decision searches the 8 best plays of the roll, each against the opponent's 21 rolls and every reply: 169 calls to the move generator and about 2,500 positions to value. At 2 plies each searched reply is searched in turn, against the 21 rolls and every play: about 93,000 positions with the top-4 filter and 318,000 with the top-8 one. A 0-ply decision takes well under a millisecond.

### Before and after

BG-47's search and BG-48's were timed on the same decisions, taking turns on each one so that both met the same load: 2,442 decisions with a choice from 60 games of the 0-ply bot (seed 2026), and every 50th of them at 2 plies. Both searches gave the same values on every decision. The laptop, an Apple M4 Max, was shared with other agents' jobs, at a load average of 8 to 17; on a quieter machine every time is about half as long, and the ratios hold.

| Search | Decisions | Median | 90th percentile | 99th percentile | Slowest | Total |
|---|---|---|---|---|---|---|
| 1 ply, top 8, before | 2,442 | 58.7 ms | 180 ms | 312 ms | 523 ms | 195 s |
| 1 ply, top 8, after | 2,442 | 36.3 ms | 110 ms | 203 ms | 316 ms | 120 s |
| 2 plies, top 8, before | 49 | 11.3 s | 31.9 s | 48.9 s | 48.9 s | 686 s |
| 2 plies, top 8, after | 49 | 6.8 s | 20.7 s | 27.7 s | 27.7 s | 371 s |
| 2 plies, top 4, before | 49 | 3.2 s | 8.5 s | 13.3 s | 13.3 s | 191 s |
| 2 plies, top 4, after | 49 | 1.7 s | 4.6 s | 9.1 s | 9.1 s | 100 s |

- **1.6 times faster at 1 ply, 1.8 to 1.9 times at 2 plies.** At 1 ply the whole gain is the cheaper score (see "What a score costs"): the table finds nothing there, and the batches save calls, not time, with an evaluator that values each position in Python. At 2 plies the table adds a fifth fewer evaluations.
- **What is left.** Profiled at 2 plies, BG-32's evaluation of the side that has just played is now about half of a decision, and the engine's move generator, untouched, about a fifth (the profiler weighs pure Python more heavily, so the shares are indicative). A vectorised evaluator, the M4 network, would leave the move generator as the main cost: the benchmark then tells whether a native one is worth it (PRD section 6.2).

### The benchmark

`make bench-search` times the searches on decisions of seeded games of the 0-ply bot, as `make bench` does the move generators, and never runs in `make check`. For each of two evaluators, the heuristic's and (since BG-56) the committed champion's, it times the fast search at 0 plies, values every decision at 1 ply with both searches and stops, before printing anything, if they disagree, then times the fast search at 2 plies, with the top-8 and the top-4 filters, on every 20th decision. It then times the champion's fast search again with the champion valuing one position a call (`td-single`), and prints the batching gain. By default it plays 10 games, a few minutes; `ARGS` passes options:

```bash
make bench-search
make bench-search ARGS="--games 60 --every 50"
uv run python backend/ai/benchmarks/search_benchmark.py --games 60 --every 50
```

Recorded on 2026-12-24 with the second command, on the same laptop at a load average of 11, before the run above:

```text
search     plies top-k decisions  median ms    p99 ms    max ms decisions/s evals/decision calls/decision  hit rate
reference      1     8     2,442       16.5      80.4     122.7        46.9        2,506        137.0         -
fast           1     8     2,442       16.0      83.5     122.1        47.2        2,245          7.5      0.0%
fast           2     8        49     3798.1   14694.2   14694.2         0.2      318,235        796.7     12.4%
fast           2     4        49     1603.9    7210.6    7210.6         0.5       93,276        238.1     12.9%
```

- The **reference** row is BG-47's search on BG-48's cheaper score, so the gap to the **fast** row at 1 ply is the batches and the table alone: a tenth fewer positions valued, 7.5 evaluator calls instead of 137, and about the same time.
- **evals/decision** and **calls/decision** are what a vectorised evaluator's time depends on; **hit rate** is the share of the table's lookups that found a value.
- The times move with the machine's load, which the header prints: compare rows of one run, not runs of different days.
- Since BG-53 the benchmark ends with a table of the evaluators alone, the TD network's among them, on batches of 300 (see the [TD network](09-td-network.md)). Since BG-56 its search table holds the champion's rows too, which the next section reads.
- The nightly run (`.github/workflows/e2e.yml`) runs `make bench` only. Adding `make bench-search` to it changes CI, which awaits the owner's approval.

### The search on the champion

BG-56 times the same searches on the committed champion, which is the first evaluator that vectorises: its rows sit under the heuristic's in the benchmark's table. Recorded on 2026-12-25 on the same laptop, with `make bench-search ARGS="--games 60 --every 50"`, at the second of two runs:

```text
Search benchmark: CPython 3.13.15, macOS-27.2.1 on arm64; load average 4.6
Workload: 2,442 decisions with a choice from 60 games of the 0-ply bot (seed 2026), every 50th at 2 plies
Evaluators: heuristic; td, the committed champion; td-single, the committed champion valuing one position a call

evaluator  search    plies top-k decisions  median ms    p99 ms    max ms decisions/s evals/decision calls/decision  hit rate
heuristic  fast          0     8     2,442        0.1       0.8       1.7      8670.3             17            1.0      0.0%
heuristic  reference     1     8     2,442       16.3      80.0     119.3        47.1          2,506          137.0         -
heuristic  fast          1     8     2,442       16.0      80.6     118.6        47.6          2,245            7.5      0.0%
heuristic  fast          2     8        49     2968.1   11431.8   11431.8         0.3        318,235          796.7     12.4%
heuristic  fast          2     4        49      881.5    3492.6    3492.6         1.1         93,276          238.1     12.9%
td         fast          0     8     2,442        0.0       0.3       0.5     16734.1             17            1.0      0.0%
td         reference     1     8     2,442       10.9      34.3      49.7        82.3          2,510          137.0         -
td         fast          1     8     2,442        8.2      36.8      59.1        98.8          2,250            7.5      0.0%
td         fast          2     8        49     1929.1   14276.2   14276.2         0.3        301,530          791.2     14.0%
td         fast          2     4        49      651.7    1915.3    1915.3         1.4         86,950          236.2     13.0%
td-single  fast          1     8     2,442       78.4     401.2     753.5         9.9          2,250        2,250.4      0.0%
td-single  fast          2     4        49     2997.1   14815.1   14815.1         0.3         86,950       86,949.8     13.0%

Batching gain of the champion's search: 10.0 times at 1 ply, 5.0 times at 2 plies
```

A run of the same workload a few minutes before, on a quieter machine, gave the champion 8 ms at 1 ply (59 ms at most), 0.38 s at 2 plies with the top-4 filter (1.5 s at most) and 1.4 s with the top-8 filter (3.9 s at most): the second run's machine was busier, and the benchmark's timings can double between runs, which is why the server's defaults below leave a margin. Compare the rows of one run.

- **The network is no longer most of a decision.** At 1 ply the champion's search decides in 8 ms against the heuristic's 16 ms, and at 2 plies with the top-4 filter in 0.65 s against 0.88 s (0.38 s against 0.87 s in the quieter run): about 2,250 positions valued at 1 ply and 87,000 with the filter at 2 plies, in 7.5 and 236 calls. A position costs the network 0.8 to 1.2 µs in a batch of 300, so its arithmetic is about 2 ms of an 8 ms decision at 1 ply; the rest is the move generator, the encoding and the search's own bookkeeping, as BG-53 predicted (not profiled here).
- **Batching pays 5 to 10 times.** Valued one position a call, as a position-at-a-time evaluation would, the same search makes 2,250 calls instead of 7.5 at 1 ply and takes 5.9 times as long in the quieter run, 10 times in the recorded one; at 2 plies, 5.4 and 5.0 times. The reference search, which batches one roll's plays (137 calls a decision), sits between them at 1 ply: 10.9 ms against 8.2 ms.
- **The table finds about the same share as the heuristic's**: 13 to 14% of the 2-ply lookups, and nothing at 1 ply, as in "The transposition table".
- **The top-8 filter at 2 plies is out of reach.** It makes about 300,000 evaluations a decision, 3.5 times the top-4 filter's, and takes 3.7 to 7.5 s on five fixed positions and up to 14.3 s in the benchmark, where the top-4 filter takes 0.7 to 1.4 s and at most 1.9 s.

### Fitting the deadline

In the pool a bot's deadline is 5 s (ADR-012).

- **1 ply fits easily.** Its slowest decision met, at a load average of 17, took 0.32 s. A test bounds a typical decision at 2.5 s, the best of three runs.
- **2 plies at a fixed depth does not fit reliably.** With the top-8 filter, a typical decision under load takes longer than the deadline. With the top-4 filter, nine decisions in ten took less than 4.6 s at a load average of 10, but the slowest took 9 s.
- **2 plies with a budget does.** `SearchPolicy(HeuristicEvaluator(), plies=2, top_k=4, budget=4.0)` answers every decision within the deadline: at 2 plies when they complete within 4 s, else at 1 ply, a second ahead of the deadline for the pool. That is the seat for the server (M5). The arena registers the same bot at a fixed depth, `heuristic-2ply`, so that a seed always gives the same games.
- **In the arena** a game of `heuristic-2ply` against `heuristic-1ply` takes about 40 s, against a second and a half for the 1-ply bot against the 0-ply one.
- **The TD bots, for a server seat (BG-56).** `td_policy(1)` needs no budget: 59 ms at most in the benchmark. `td_policy(2, top_k=4, budget=DEADLINE_BUDGET)`, with a budget of 4.0 s, answers at 2 plies in every position measured (1.9 s at most, 3 times inside the deadline) and falls back to the deepest search it completed only on a machine busy enough to take 4 s over it; the top-8 filter at 2 plies does not fit. A test seats `td-1ply` through a real pool with the 5 s deadline on five fixed positions, and the budgeted 2-ply seat the same, and neither falls back.

### 2 plies against 1 ply

A first measurement, too short to conclude, on a seed no other run used:

```bash
uv run backgammon-arena heuristic-2ply heuristic-1ply --games 40 --seed 248 --duplicate
```

```text
heuristic-2ply against heuristic-1ply: 40 games from seed 248.
Single money games without the cube; the players take turns at White.
Each pair of games has the same dice, with the sides swapped.

                Wins  Win rate  95% interval    Gammons  Backgammons  Points
heuristic-2ply    22     55.0%  39.8% to 69.3%        6            0      28
heuristic-1ply    18     45.0%  30.7% to 60.2%        1            0      19

Points per game for heuristic-2ply: +0.225, 95% interval -0.148 to +0.598.
Win-rate interval: Wilson score.
Points interval: normal approximation over 20 pairs.
```

The run took 1,575 s, at a load average of 9 to 12. The 2-ply bot is ahead by 0.225 points per game, but the interval includes zero: 20 pairs cannot tell. The pairs vary by about 0.85 points, as the gate's did: if the true advantage is the one measured, about 130 pairs, three hours of this laptop, would clear zero nine times in ten; if it is 0.1 points, about 670 pairs, fifteen hours.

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
- **The arena**: the search bots are registered and listed by `--help`, and a short duplicate run plays them.
- **The fast search** (BG-48): the differential properties above; a seeded game's decisions give the reference's values at 1 ply, and at 2 plies with a top-2 filter; a 1-ply decision makes 1 + 8 evaluator calls, no position is evaluated twice in a decision, and finished games never reach the evaluator; a table given to the search is filled, then answers every lookup of the same search.
- **The table**: it never holds more than its capacity; the old generation goes first; an entry found there survives the next turnover; its counters; the keys tell the plies and the side on roll apart.
- **The cheaper score**: on drawn boards, the own terms equal the full evaluation's and the score equals BG-47's formula, exactly.
- **The budget**: on a clock that ticks a second a reading, a generous budget reaches the depth asked, a budget of 8 s completes 1 ply and stops 2 plies at its first chance node, a budget of 0.5 s answers with 0 plies, and 0 plies reads the clock once; the bot's budget settings, its choice, its pickling, and the deadline met through a real pool without the fallback.
- **The benchmark**: a one-game, 1-ply run exits 0 and prints its table.

## For the next tickets

- **The M4 network** (BG-53) implements `Evaluator` with no change to the search, as these notes asked: it returns the cubeless equity of the side on roll from its five outputs; a position's value moved with its batch by 1.1e-16 at worst on 21,600 measured positions, far inside the 1e-12 the differential checks allow; it keeps no state; and a forward pass values a batch of 300 positions at 0.9 µs a position, against 6.2 µs for the heuristic, so the move generator becomes a TD search's main cost (see the [TD network](09-td-network.md)). BG-56 timed its decisions at 1 and 2 plies (see "The search on the champion").
- **A server seat** (M5) plays `SearchPolicy(..., plies=2, top_k=4, budget=...)` with the budget a margin below its agent's deadline, or 1 ply without one; the arena keeps fixed depths. On the champion that is `td_policy(2, top_k=4, budget=DEADLINE_BUDGET)`, or `td_policy(1)`.
- **The nightly run**: `make bench-search` is ready for `.github/workflows/e2e.yml`, which runs only `make bench` today; adding it changes CI and awaits the owner's approval.
