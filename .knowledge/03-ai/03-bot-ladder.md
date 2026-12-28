# Bot Ladder

The platform's built-in opponents form a ladder, from a bot that plays at random to a neural network trained by self-play (FR-302). Each rung is measured against the one below it, and each plugs into the same two contracts: a bot that computes is a `Policy`, run as a seat by `PolicyAgent`; a bot that waits on the network is an `Agent` (see the [agent contracts](01-agent-contracts.md)). This page lists the rungs, what each adds and where it plugs in. The random, heuristic and PubEval bots and the n-ply search exist today, and so does the Claude opponent, which plays in the arena and, since BG-65, against players in the browser, as three catalogue bots, one per model; the TD network exists too, with its learner (the [TD training](11-td-training.md)) and its first champion, committed by the gate of BG-55 (the [TD champion](12-td-champion.md)); the TD bots of the ladder, `td-0ply`, `td-1ply` and `td-2ply`, play it at 0, 1 and 2 plies in the arena since BG-56, with their speed and their strength measured below, and they decide the doubling cube by Janowski's model and the take points of a match equity table since BG-58 (the [cube strategy](14-cube-strategy.md)).

## The rungs

| Bot | Ticket or milestone | How it chooses a play | Cube | Contract |
|---|---|---|---|---|
| Random | BG-20, done | uniformly among the legal plays, from a seeded source | never doubles, always takes | `Policy` |
| Heuristic | BG-32, done | a hand-written evaluation of each resulting position, in pips (the race, blots and their shots, made points, primes, back checkers, the bar, the bear-off); ties go to the lowest play id (see the [heuristic bot](05-heuristic.md)) | the baseline rule: in a match, never when a win already gives the match and at once when the opponent's would; otherwise doubles only a won race and drops only a lost one, by the Keith count | `Policy` |
| PubEval | BG-33, done | Tesauro's published linear evaluation of each resulting position, with his race and contact weights: the standard benchmark (see [PubEval](06-pubeval.md)) | the same baseline as Heuristic | `Policy` |
| n-ply search | BG-47 and BG-48, done | expectiminimax over the 21 distinct rolls on an evaluator that values positions as a cubeless equity, with a top-k filter; the arena's `heuristic-1ply` looks one roll ahead on the calibrated, two-sided heuristic evaluation (top 8), `heuristic-2ply` two rolls ahead (top 4), and `heuristic-0ply` is the same evaluator's greedy play; the bots search with the fast search, which evaluates a chance node's positions in one batch, reuses values through a transposition table and, for a server seat, answers within a time budget (see the [n-ply search](08-search.md)) | the baseline, as Heuristic | `Policy` |
| TD-Gammon | M4: the network, its files and its evaluator done (BG-53), its learner (BG-54), its first champion, gated against PubEval (BG-55), and the bots, `td-0ply`, `td-1ply` and `td-2ply` (BG-56) | a 196-80-5 network trained by self-play for 300,000 games, at 0-ply and inside the n-ply search (1 ply with the top-8 filter, 2 plies with the top-4 filter), through its `TDEvaluator` (see the [TD network](09-td-network.md), its [training](11-td-training.md) and the [champion](12-td-champion.md)) | BG-58: Janowski's model for money games and the take points of a match equity table (Kazaross-XG2) for matches, from the network's own chances of the position; `td-0ply-baseline` and `td-1ply-baseline` keep the baseline rule, to measure it against (see the [cube strategy](14-cube-strategy.md)) | `Policy` |
| Claude, ChatGPT | BG-34 and BG-82, done; Claude in the product since BG-65 (ChatGPT follows): one arena bot for each model, recorded and guarded by a spend cap (see [LLM Players](16-llm-players.md)); the model comparison is BG-83, in [the tournament](17-llm-tournament.md) | one Messages API call per play with a real choice, choosing among the numbered legal plays, with a one-line comment; the heuristic bot plays whenever Claude cannot (see the [Claude opponent](07-claude.md)) | the heuristic bot's baseline, with no call (ADR-014) | `Agent` |

Every policy bot answers resignation offers by the shared rule; the cube strategy does not change it (ADR-012). None of them offers to resign.

## The ladder in the product

The server seats every rung (BG-63): each is a user of kind `bot` with a fixed id, seeded when the server starts, played by a `PolicyAgent` in the shared [process pool](02-process-pool.md) with the 5 s deadline and the heuristic fallback. `GET /api/v1/bots` lists them, weakest first, with their ratings (see `.knowledge/02-protocol/04-rest-api.md`), and `POST /api/v1/matches` and the Bot API's `POST /api/v1/bot/matches` take their ids.

| Id | Name | The seat plays | Rating key |
|---|---|---|---|
| `bot-random` | Random | the random policy | `random` |
| `bot-heuristic` | Heuristic | the heuristic policy | `heuristic` |
| `bot-pubeval` | PubEval | the PubEval policy | `pubeval` |
| `bot-heuristic-1ply` | Heuristic 1-ply | the search, 1 ply, on the heuristic evaluator (tens of milliseconds a decision, so no budget) | `heuristic-1ply` |
| `bot-td-0ply` | TD 0-ply | the champion's greedy play, with the cube strategy | `td-0ply` |
| `bot-td-1ply` | TD 1-ply | the champion at 1 ply, top 8 (59 ms at most in the benchmark) | `td-1ply` |
| `bot-td-2ply` | TD 2-ply | the champion at 2 plies, top 4, within a 4 s budget (`BG_BOT_BUDGET`), under the deadline | `td-2ply` |

**Beside the ladder (BG-88).** Four more bots, after the seven, play the two best TD variants of the [variants report](20-td-variants-results.md): the same `Policy` seat, in the same pool, with the same deadline, fallback and cube strategy, on a model of its own. They come after the ladder, by depth (0 ply, then 1 ply) and the cheaper network first, which the ratings do not reorder, as they do not reorder the ladder; the ladder's ids and order are as they were, the catalogue's rung numbers go on from 8, and Claude's bots follow them.

| Id | Name | The seat plays | Rating key |
|---|---|---|---|
| `bot-td-expert-80-0ply` | TD Expert 80, 0-ply | `td-expert-80` (229 inputs, 80 hidden units) greedy, with the cube strategy (0.25 ms a decision) | `td-expert-80-0ply` |
| `bot-td-expert-deep-0ply` | TD Expert Deep, 0-ply | `td-expert-deep` (229 inputs, 128 and 64 hidden units) greedy (0.26 ms) | `td-expert-deep-0ply` |
| `bot-td-expert-80-1ply` | TD Expert 80, 1-ply | `td-expert-80` at 1 ply, top 8 (14.5 ms) | `td-expert-80-1ply` |
| `bot-td-expert-deep-1ply` | TD Expert Deep, 1-ply | `td-expert-deep` at 1 ply, top 8 (15.6 ms) | `td-expert-deep-1ply` |

They are `ModelPolicy` values, as the ladder's TD seats are `ChampionPolicy` values: a name and the settings, with the model found in the worker's cache; the pool's workers load the champion and every installed variant as they start (`warm_models`). A model that cannot be loaded makes its bots unavailable, as the champion's do. They say no numbers of their own after a play, since the commentary line is computed by the champion's network (BG-64, BG-66).

`heuristic-0ply` (level with PubEval) and `heuristic-2ply` (about 35 s a game against PubEval) are arena bots only. The server's seats search a budget, not a fixed depth, so a seed no longer gives the same games there: the arena keeps the fixed depths.

- **The order.** The list is in the order above, the fixed order of the measured ladder. The ratings of the offline report (BG-59, see the [ratings](15-ratings.md) page) are shown next to it, not sorted by: the committed report agrees with the fixed order for every bot it rates but Heuristic and PubEval, which the ladder calls level (the interval of Heuristic against PubEval holds zero) and whose order swaps between seeds in the report's own check, so they keep the ladder's order; a test fails the build if a new report disagrees with the order anywhere else, so that someone decides which is right. A bot the report does not know, today TD 2-ply, keeps its place and has no rating.
- **The ratings.** Each bot's rating is its FIBS rating, the matches it was rated on and won, and its points per game against PubEval with the 95% interval; the list also carries the run's size (`ratings_run`: its date, the length of the matches, how many were rated and how many each pair played, the cube). They are relative, from 5-point matches with the cube, bots only, and every bot started at 1500. The report is read once, at start-up, from `backend/ai/src/backgammon_ai/models/ratings.json` with `backgammon_ai.ratings.read_report`; a report that is missing, damaged or of another version leaves every rating and the run out and is logged, and the list still works (`backgammon_server.infrastructure.ratings`).
- **The network, once per worker.** The TD seats are `ChampionPolicy` values: their settings, and the champion found in the worker's cache, which the pool's workers load as they start. A champion that cannot be loaded makes the three TD bots *unavailable*: the list says so, a request for one is refused with 409 `BOT_UNAVAILABLE`, the cause is logged once, and the server starts and plays the other four.
- **Entries are data.** A catalogue entry is an id, a name, a summary, the report's key, a seat factory and an availability check, so a later ticket adds Claude's, one entry for each model, by appending to the tuple that builds the catalogue. A seat is built from the pool, the tuning (deadline and budget) and the seat options of the match, which the ladder ignores and Claude reads its difficulty from. Nothing in the seating assumes a person on the other side: a match between two catalogue bots is two `seat_of` calls and one match record.

## Where each bot plugs in

- **Policies** subclass `Policy`, stay picklable and stateless, and need only answer the questions they are asked. `policy_decision` settles forced decisions and resignation answers before asking them, and checks their answers. Large tables (PubEval's weights, the network's parameters) are configuration: each worker's copy loads or carries them. The arena's TD bots carry the network, 130 KB, which costs a worker 24 µs a decision, and its per-unit builds share one champion per process (BG-56); the server's TD seats are `ChampionPolicy` values that carry no network, and the pool's workers load the champion once, as they start (BG-63).
- **The fallback chain.** Every `PolicyAgent` has a fallback policy for deadlines and failures. In production it is the heuristic bot, which decides in a fraction of a millisecond typically and in about a twentieth of a second in the worst position found (see the [heuristic bot](05-heuristic.md)). The Claude agent falls back to the heuristic bot on a refusal, a `max_tokens` stop, an invalid or out-of-range answer, a timeout after its retry, or any API error, and while it is unavailable (ADR-014).
- **Evaluators** plug into the search: an `Evaluator` values a batch of positions, each for its side on roll, as a cubeless equity, and `SearchPolicy` looks past each play with it (see the [n-ply search](08-search.md)). The heuristic's evaluation, made two-sided and calibrated, is one; the TD network's `TDEvaluator` is another, which the search took without a change (see the [TD network](09-td-network.md)).
- **Agents** implement `decide` directly. The Claude agent uses the same vocabulary: it skips forced decisions with `forced_decision`, numbers `request.plays` in its prompt, range-checks the answer with `request.allows`, and falls back through `policy_decision`. It waits on the network, not the CPU, so it needs no process pool, and it registers in the arena as `claude` when the `llm` extra is installed.

## Measuring bots

The [arena](04-arena.md) plays any two registered bots against each other, offline, in single money games without the cube by default, with seeded dice, and reports wins and points per game with their 95% intervals; BG-32's gate, for one, is read from `uv run backgammon-arena heuristic random --games 1000 --seed 1`. It runs on the engine and the decider only, through the same loop as the server's matches: `pending_decision`, a seat's decision, `to_command`. A duplicate-dice mode plays pairs of games with the same dice and swapped sides, which the M4 gating needs. Since BG-57 it also plays what ratings are about: matches to n points with the doubling cube and the Crawford rule (`--length 5 --cube`), money games with the cube, and a round-robin (`backgammon-arena roundrobin random heuristic pubeval --length 5 --cube`) that plays every pair of the listed bots over worker processes, ranks them with their intervals and writes every match to a versioned JSON log, which the FIBS ratings of BG-59 (`backgammon-arena ratings LOG`, see [the ratings](15-ratings.md)) and the cube strategy's measurement (BG-58) build on. Bots that have only the baseline cube rule give its answers at every cube decision. Each bot joins the arena with one entry in its registry, under the name the command line uses.

The ladder's gates:

- Heuristic wins at least 90% against Random (BG-32): it won 998 of 1,000 games;
- PubEval beats Random with 95% confidence (BG-33): passed, with 994 wins in 1,000 games and a win-rate interval from 98.7% to 99.7%;
- the n-ply search beats its own 0-ply play (BG-47): passed, `heuristic-1ply` scoring +0.082 points per game against `heuristic-0ply` over 1,000 duplicate-dice games, with an interval from +0.011 to +0.153; a confirming run of 1,000 more games measured +0.068 (−0.001 to +0.137), and both together +0.075 (+0.026 to +0.124);
- 2 plies against 1 ply (BG-48), a measurement rather than a gate: `heuristic-2ply` scored +0.225 points per game against `heuristic-1ply` over 40 duplicate-dice games, with an interval from −0.148 to +0.598: too few games to conclude;
- the TD bots (BG-56), measurements rather than gates: `td-0ply` scored +0.387 points a game against PubEval (10,000 games, the gate's report reproduced to the last digit) and +0.132 against `heuristic-1ply`; `td-1ply` +0.172 against `td-0ply` (3,000 games); `td-2ply` +0.009 against `td-1ply` over 480 games, inconclusive (see "TD-Gammon on the ladder" below);
- the cube strategy (BG-58), a measurement against the baseline cube rule: `td-0ply` scored +0.272 points per match over `td-0ply-baseline` in 4,000 duplicate-dice matches to 5 points with the cube (interval +0.251 to +0.293) and +0.460 points per game in 4,000 money games with the cube and the Jacoby rule (+0.427 to +0.494); `td-1ply` +0.256 points per match in 500 matches (+0.200 to +0.312): conclusive, against a baseline that is a weak cube player (see the [cube strategy](14-cube-strategy.md));
- a TD network is promoted only if it beats the champion with 95% confidence over 10,000 duplicate-dice games (M4, BG-55): the first champion passed against PubEval, at 0 plies, scoring +0.387 points per game over 10,000 duplicate-dice games, with an interval from +0.361 to +0.412 (62.4% of the games; the gate, its report and how to reproduce it are in the [TD champion](12-td-champion.md)); the gate's rule is that the lower end of the interval is above zero, and `backgammon-promote` refuses a candidate whose report failed it, belongs to other weights, played fewer than 10,000 games or is not the newest.

## TD-Gammon on the ladder

BG-56 put the committed champion in the arena as three bots, the [n-ply search](08-search.md) over `TDEvaluator` at fixed depths, so that a seed always gives the same games:

| Bot | Search | Median decision | 99th percentile | Slowest |
|---|---|---|---|---|
| `td-0ply` | the play the network values best | under 0.05 ms | 0.3 ms | 0.5 ms |
| `td-1ply` | one roll ahead, top-8 filter | 8.2 ms | 36.8 ms | 59.1 ms |
| `td-2ply` | two rolls ahead, top-4 filter | 0.65 s | 1.9 s | 1.9 s |

The times are those of `make bench-search ARGS="--games 60 --every 50"` on an Apple M4 Max at a load average of 4.6: 2,442 decisions at 0 and 1 ply and 49 at 2 plies, where the 99th percentile is the slowest decision; a quieter run a few minutes before gave `td-2ply` a median of 0.38 s and 1.5 s at most (see "The search on the champion" in the [n-ply search](08-search.md)). For a server seat the defaults are `td_policy(2, top_k=4, budget=DEADLINE_BUDGET)`, a budget of 4.0 s under the 5 s deadline, or `td_policy(1)`, which needs none; the top-8 filter at 2 plies takes 3.7 to 7.5 s on fixed positions and does not fit. The cube is decided by the cube strategy (BG-58) and the resignation answers are the baseline's, as for every search bot.

### The order of strength

Every rung against PubEval, in single money games without the cube, with duplicate dice; points per game for the first bot, with the 95% interval over the pairs. Commands are `uv run backgammon-arena BOT pubeval --games N --duplicate --seed S`:

| Bot | Games | Seed | Wins | Points per game against PubEval | 95% interval |
|---|---|---|---|---|---|
| `random` | 2,000 | 59 | 0.2% | −2.506 | −2.534 to −2.478 |
| `heuristic` | 5,000 | 59 | 50.0% | +0.008 | −0.028 to +0.044 |
| `pubeval` | | | | 0, by definition | |
| `heuristic-0ply` | 5,000 | 59 | 51.0% | +0.037 | +0.002 to +0.072 |
| `heuristic-1ply` | 1,000 | 59 | 57.7% | +0.185 | +0.103 to +0.267 |
| `td-0ply` | 10,000 | 0 | 62.4% | +0.387 | +0.361 to +0.412 |
| `td-1ply` | 5,000 | 59 | 67.2% | +0.519 | +0.484 to +0.555 |
| `td-2ply` | 300 | 59 and 590 | 68.7% | +0.597 | +0.435 to +0.758 |

`heuristic-2ply` is not on the table: a game of it against PubEval takes about 35 s. The ladder's order, from the weakest, is therefore:

1. `random`, 2.5 points a game behind PubEval, which wins nine games in ten by a gammon or a backgammon;
2. `heuristic` and `pubeval`, level (the heuristic's interval holds zero);
3. `heuristic-0ply`, just ahead of PubEval;
4. `heuristic-1ply`, +0.19: a ply of search is worth +0.15 on the heuristic evaluator;
5. `td-0ply`, +0.39: the network's greedy play is ahead of the heuristic's 1-ply search (below);
6. `td-1ply`, +0.52: a ply of search is worth +0.13 against PubEval and +0.17 against `td-0ply`;
7. `td-2ply`, +0.60, with an interval that holds `td-1ply`'s +0.52: against `td-1ply` itself it shows no advantage that 480 games can see (below), so the ladder places it level with `td-1ply`, perhaps above.

`heuristic-2ply` sits above `heuristic-1ply` by BG-48's inconclusive measurement, and its place against the network is not measured. The points against PubEval are not additive, and the intervals of neighbouring rungs overlap in places: the pairs of neighbours below are the measurements that order them.

### The ratings

BG-59 rates the ladder with the FIBS formula, from a seeded round-robin of 100 matches to 5 points with the cube for each of 15 pairs (seed 1, 1,500 matches), and measures each bot against PubEval; the report is committed as `backend/ai/src/backgammon_ai/models/ratings.json`, and [the ratings](15-ratings.md) page has the commands, the sizes, the durations and how stable the numbers are:

| Rank | Bot | Rating | Points per game against PubEval (1,000 games) |
|---|---|---|---|
| 1 | `td-1ply` | 2067.8 | +0.512 (+0.431 to +0.593) |
| 2 | `td-0ply` | 1917.3 | +0.410 (+0.329 to +0.491) |
| 3 | `heuristic-1ply` | 1612.1 | +0.144 (+0.066 to +0.222) |
| 4 | `heuristic` | 1459.3 | +0.013 (−0.070 to +0.096) |
| 5 | `pubeval` | 1381.9 | 0, by definition |
| 6 | `random` | 559.1 | −2.503 (−2.547 to −2.459) |

The table is the first run. BG-88 continued the report with a second run of 14 bots, the six and the TD variants' (60 matches a pair, seed 4, dated 2026-12-28), after which the committed ratings of the six are `td-1ply` 1868.0, `td-0ply` 1684.2, `heuristic-1ply` 1370.4, `pubeval` 1186.0, `heuristic` 1182.6 and `random` 255.6: the same order and the same points per game against PubEval, on a scale that eight new bots have shifted down by about 200 to 300 points ([the ratings](15-ratings.md) page says why; only differences mean something).

The ratings order the groups of the ladder as the points against PubEval do: Random, then the heuristic and PubEval, which are level (a second seed puts PubEval above the heuristic: they are not separated), then `heuristic-1ply`, `td-0ply` and `td-1ply`. `td-2ply`, `heuristic-0ply` and `heuristic-2ply` are not rated yet: a match of `td-2ply` takes minutes, and they join by a later run, which continues from the report.

### The neighbouring rungs

Each is a seeded run of `uv run backgammon-arena FIRST SECOND --games N --duplicate --seed S`, with a seed no other run used (the reproduction uses the gate's, 0). The durations are of runs that shared a laptop with other jobs.

| First against second | Games | Seed | Points per game for the first | 95% interval | Duration |
|---|---|---|---|---|---|
| `td-0ply` against `pubeval` | 10,000 | 0 | +0.387 | +0.361 to +0.412 | 107.9 s |
| `td-0ply` against `heuristic-1ply` | 1,000 | 58 | +0.132 | +0.054 to +0.210 | 2,139.6 s |
| `td-1ply` against `td-0ply` | 3,000 | 56 | +0.172 | +0.128 to +0.216 | 1,775.0 s |
| `td-2ply` against `td-1ply` | 480 | 560, 561, 562 | +0.009 | −0.095 to +0.112 | 3,362, 3,430 and 3,565 s, in parallel |

- **The reproduction agrees with the gate.** `td-0ply` against `pubeval` from seed 0 gave 6,237 wins, 1,932 gammons, 200 backgammons and +0.3866 points a game, the gate's report to the last digit (see the [TD champion](12-td-champion.md)).
- **The network at 0 plies beats the heuristic's search at 1 ply**, 530 wins to 470, +0.132 points a game, the lower end of the interval above zero.
- **One ply of search on the network adds +0.172 points a game** over its greedy play, 56.4% of the games, with an interval of 0.09 points over 1,500 pairs: conclusive.
- ****Two plies show no edge over one ply that 480 games can see.** `td-2ply` against `td-1ply` scored +0.009 points a game, 243 wins to 237 (50.6%), with an interval from −0.095 to +0.112 over 240 pairs, which is **not conclusive**: it rules out an advantage of more than about 0.11 points a game, and not a smaller one. The pairs vary by about 0.82 points, so resolving an advantage of +0.05 nine times in ten would take about 2,800 pairs, 5,600 games, some 16 hours of this laptop, and +0.10 about 700 pairs. Depth and filter are mixed in this comparison: `td-2ply` keeps the top 4 plays at each node and `td-1ply` the top 8.**

### How the runs were made

- The two 2-ply results are each pooled from several runs of the command line above: `td-2ply` against `td-1ply` from three runs of 160 games (seeds 560, 561 and 562), `td-2ply` against `pubeval` from two of 150 (seeds 59 and 590). A game of `td-2ply` takes about 10 to 20 s of one processor, so a single run of any useful size would take hours. The reports are pooled: the pooled mean weights every pair equally, and its standard error is the square root of the sum of the squared standard errors of the runs (each read back from its interval) over the number of pairs, each run's weighted by its share of them. Wins, gammons, backgammons and points are summed, and the win rate's Wilson interval is computed over the pooled games.
- Each run is one single-threaded process (`VECLIB_MAXIMUM_THREADS=1`, which changes no report: a 200-game run gave the same bytes with and without it). The first launch of the runs, ten processes at once, starved the laptop and was stopped; the numbers above come from the runs that finished, four at a time.
- A game's result depends on its seed and the code alone: games `2k` and `2k + 1` of a seed are the same in a run of 100 games and in one of 10,000, so a run can be repeated, or extended, with `--games`.
