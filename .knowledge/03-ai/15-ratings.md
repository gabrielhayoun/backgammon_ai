# Ratings

The built-in bots are rated with the formula of FIBS, the First Internet Backgammon Server, which accounts for the length of the match (BG-59, FR-209, US-23, ADR-011). Only bots are rated: people play as guests and never against each other (ADR-010), and outside bots do not play in the arena. A rating is computed offline, from a seeded [round-robin](04-arena.md) of matches to n points with the doubling cube: `backgammon-arena ratings LOG` rates the matches of the round-robin's JSON log one after the other, in the order they were played, measures each bot's points per game against PubEval, and writes a versioned JSON report that is committed beside the champion, `backend/ai/src/backgammon_ai/models/ratings.json`. The bot catalogue (BG-63) and the leaderboard (BG-71) read that file. This page explains the formula, the command, the report, the first report with how stable it is, and what a reader of a rating must know.

## The formula

For a match to `N` points won by a bot rated `D` points above its opponent (`D` is negative for an underdog), before the match:

- the winner's chance of winning was `P = 1 / (1 + 10 ** (-D * sqrt(N) / 2000))`, which is one half at equal ratings and grows with the match length, since a longer match gives the better bot more time to show it;
- the points at stake are `4 * sqrt(N)`;
- the winner gains the stake times the chance it had of losing, `stake * (1 - P)`, and the loser loses the same: an upset moves the ratings more than an expected win does. Each side's change is scaled by its own factor (below).

Worked by hand, for two bots with a factor of 1:

| Match | Chance of the favourite | Favourite wins | Underdog wins |
|---|---|---|---|
| equal ratings, 1 point | 0.5 | +2 and −2 | +2 and −2 |
| equal ratings, 9 points | 0.5 | +6 and −6 | +6 and −6 |
| a lead of 200, 9 points (stake 12) | 0.66614 | +4.006 and −4.006 | +7.994 and −7.994 |
| a lead of 200, 1 point (stake 4) | 0.55731 | +1.771 and −1.771 | +2.229 and −2.229 |

The figures match FIBS's published tables (a lead of 200 wins a 9-point match 66.6% of the time; the stake of a 3-point match is 6.9). The code computes the chance as `0.5 + 0.5 tanh(x / 2)`, the same logistic, which cannot overflow however large the difference. The formula is `backgammon_ai.ratings.fibs`: `win_probability(difference, length)`, `stake(length)`, `rate_match` and `rate_matches`. It is pure: no I/O, no clock, no random number, no numpy.

## The factor

Every bot starts at 1500, as every player does on FIBS. FIBS ramps a newcomer's changes until it has 400 experience points, the total length of the matches it has rated; a bot has no history on a server, so it counts the same way, from the matches it has been rated on: the factor `ramp(experience)` is **5 at no experience, falling in a straight line to 1 at 400 match points, and 1 beyond**. A bot's experience is in the report, so a later run continues the ramp.

The ramp was chosen over a constant by measuring the first report's log (seed 1, 1,500 matches) with each factor, and shuffling the order of the same matches 100 times to see how much the order alone moves a rating:

| Factor | td-1ply | td-0ply | heuristic-1ply | heuristic | pubeval | random | order sd (all but random) |
|---|---|---|---|---|---|---|---|
| the ramp | 2068 | 1917 | 1612 | 1459 | 1382 | 559 | 16 to 23 |
| constant 1 | 2022 | 1877 | 1601 | 1455 | 1381 | 664 | 15 to 22 |
| constant 2 | 2146 | 1945 | 1638 | 1499 | 1364 | 409 | 29 to 42 |
| constant 5 | 2286 | 1979 | 1644 | 1634 | 1384 | 74 | 63 to 81 |

A larger constant reaches further and shakes the order dependence two to four times more. Once its 400 points are spent (80 matches of 5 points) the ramp is a constant 1, and for a run of this size it agrees with it, to within the order noise, for every bot that wins matches; it differs for Random, which never wins, in the first steps. The ramp is FIBS's own device, with constants that are not ours to tune, and a bot that joins in a later run (`td-2ply`) starts with the faster factor, as a newcomer does.

## The order

Sequential updates depend on the order of the matches, so the order is part of the result: the same results in another order give other ratings (the standard deviation over random orders is 16 to 23 points in the first report). The round-robin plays round by round, round `r` holding unit `r` of every pair with the pairs in an order the seed shuffles, and writes each match's place `order` in its JSON log. The command rates the matches in `order`, whatever the order of the lines in the file, so the same log always gives the same ratings. A log cut short by Ctrl-C holds a prefix of the schedule, which has about as many matches in each pair, and is rated as it is.

## Rating a round-robin

```bash
VECLIB_MAXIMUM_THREADS=1 uv run backgammon-arena roundrobin random heuristic pubeval heuristic-1ply td-0ply td-1ply \
    --matches 100 --length 5 --cube --duplicate --seed 1 --workers 2 --json round-robin-seed1.json
VECLIB_MAXIMUM_THREADS=1 uv run backgammon-arena ratings round-robin-seed1.json \
    --out backend/ai/src/backgammon_ai/models/ratings.json --date 2026-12-25 --pubeval-games 1000 --workers 2
```

| Argument | Meaning | Default |
|---|---|---|
| `LOG` | the file `roundrobin --json` (or the series command with `--length`) wrote: matches to n points | required |
| `--out PATH` | continue from the report at `PATH` if it exists, append this run to its history, and write it back | write nothing: the table only |
| `--date YYYY-MM-DD` | the run's date, for the history | today, UTC |
| `--pubeval-games N` | duplicate-dice money games each bot plays against PubEval: an even number of 4 or more, or 0 for none | 2,000 |
| `--pubeval-seed S` | the seed of those games | the log's seed |
| `--workers K` | processes that play the PubEval games | one per processor |

The command prints the table below to standard output and its timing to standard error. The same log, date and seed give the same text and the same file, byte for byte, whatever the number of workers (the PubEval games are cut into tasks of 100 games whose seeds depend on the seed, the bot and the task alone, played over the workers and read in order). The exit status is 0 when the run ends, 2 for a usage error, a log or a report that cannot be read, a log of money games, a bot the arena does not know (when measuring), a log already rated or a file that cannot be written, and 130 after Ctrl-C, which writes nothing. `ratings` is a reserved bot name, as `roundrobin` and `human` are.

- **A log is rated once.** The report keeps the SHA-256 of each log it has rated and refuses the same log a second time, so a run cannot be counted twice.
- **Continuing.** Given an existing `--out`, the new matches continue from each bot's rating and experience in it; a bot that did not play keeps its rating and history; a new bot starts at 1500 with its factor at 5. A report rated with another starting rating or another ramp is refused.
- **Money games, people, outside bots.** A log of money games has no match length and is refused; a name is rated only if it played the log's matches, and measured only if it is in the arena's registry. There is no way to add a person or an outside bot. A bot that plays itself cannot be rated.

## The report

`ratings.json` is one JSON document, format `backgammon-bot-ratings`, version 1:

```json
{
  "format": "backgammon-bot-ratings",
  "version": 1,
  "start_rating": 1500.0,
  "ramp_start": 5.0,
  "ramp_points": 400,
  "runs": [
    {"date": "2026-12-25", "seed": 1, "length": 5, "crawford": true, "max_cube": 64,
     "duplicate": true, "matches_per_pair": 100, "matches": 1500, "games": 5183,
     "log_sha256": "a4339eb7...e4299ca", "bots": ["random", "heuristic", "pubeval", "heuristic-1ply", "td-0ply", "td-1ply"]}
  ],
  "bots": [
    {"name": "td-1ply", "rating": 2067.81, "matches": 500, "wins": 412, "games": 1502, "experience": 2500,
     "pubeval": {"games": 1000, "wins": 662, "seed": 1, "points_per_game": 0.512, "low": 0.431, "high": 0.593},
     "history": [{"date": "2026-12-25", "seed": 1, "matches": 500, "wins": 412,
                  "before": 1500.0, "after": 2067.81, "change": 567.81}]}
  ]
}
```

| Field | Meaning |
|---|---|
| `start_rating`, `ramp_start`, `ramp_points` | the constants the ratings were made with; the reader refuses a report whose constants are not the code's |
| `runs[]` | every run, oldest first: its date, the round-robin's seed and rules (`length`, `crawford`, `max_cube`, where 1 is no cube, `duplicate`, `matches_per_pair`), the matches and games rated, the SHA-256 of the log's bytes and the bots that played |
| `bots[]` | every rated bot, best first (ties by name) |
| `rating` | the FIBS rating after the last run, to two decimals |
| `matches`, `wins`, `games` | what stands behind it, over every run |
| `experience` | the total length of those matches in points: the ramp's input |
| `pubeval` | the bot's wins, points per game and 95% interval over the pairs, in single money games without the cube with duplicate dice, to three decimals; `null` if never measured, and for PubEval itself, which is 0 by definition |
| `history[]` | one entry for each run the bot took part in: date, seed, its matches and wins in the run, its rating `before` and `after`, and the `change` |

The file is written with two-space indentation and a final newline. `read_report(text)` validates it strictly: the format and version, exactly the fields above, whole numbers and finite numbers where expected, dates written `YYYY-MM-DD`, bots listed once and best first, and a history that adds up to its bot's totals (matches, wins, the last `after` equal to the rating, each `change` the difference). Anything else raises `InvalidRatingsError`. A new field, or a change to the formula or the factor, is a new format version, which a reader then reads beside the old one, as the champion's manifest does (ADR-013). `add_run(previous, run, outcome, pubeval)` appends a run.

## The first report

The ladder in 5-point matches with the cube and the Crawford rule, from duplicate dice: Random, Heuristic, PubEval, `heuristic-1ply`, `td-0ply` and `td-1ply` (the TD bots double and take by the cube strategy of [BG-58](14-cube-strategy.md); the others follow the baseline cube rule). `td-2ply` is not in it, nor are `heuristic-0ply` and `heuristic-2ply`: a match of `td-2ply` takes minutes (a game is 10 to 20 s of one processor), so a round-robin with it would take hours, and a short one would give a rating that is still in the ramp. It joins by a later run, which continues from this report. The date of the run is 2026-12-25, on an Apple M4 Max laptop that other jobs shared (load averages of 6 to 40).

| Step | Command | Size | Seed | Duration |
|---|---|---|---|---|
| the round-robin | `roundrobin random heuristic pubeval heuristic-1ply td-0ply td-1ply --matches 100 --length 5 --cube --duplicate --workers 4 --json LOG` | 1,500 matches (5,183 games), 100 for each of 15 pairs | 1 | 1,065.3 s with 4 workers |
| the ratings and PubEval | `ratings LOG --out ratings.json --date 2026-12-25 --pubeval-games 1000 --workers 2` | rating: 0.02 s; PubEval: 1,000 games for each of 5 bots | 1 | rating 0.01 s; PubEval 1,033.0 s with 2 workers |
| a second round-robin, for stability only, not committed | the same, `--seed 2` | 1,500 matches (5,185 games) | 2 | 995.4 s with 4 workers |

The round-robin ran before the CPU was limited to two processes, so it used four; the measure against PubEval was run with two, and at 1,000 games rather than the command's default of 2,000 to spare the machine (the interval is about 40% wider than at 2,000). Each run is one command: `ratings` reads the log, so the report is rebuilt from it (with `--pubeval-games 0`, the same ratings in a fraction of a second). The ratings are:

```text
#  Bot              Rating   Change  Matches won  Win rate  Points per game against PubEval      95% interval
1  td-1ply         2067.81  +567.81   412 of 500     82.4%                           +0.512  +0.431 to +0.593
2  td-0ply         1917.29  +417.29   376 of 500     75.2%                           +0.410  +0.329 to +0.491
3  heuristic-1ply  1612.14  +112.14   272 of 500     54.4%                           +0.144  +0.066 to +0.222
4  heuristic       1459.25   -40.75   225 of 500     45.0%                           +0.013  -0.070 to +0.096
5  pubeval         1381.90  -118.10   215 of 500     43.0%                 0, by definition
6  random           559.14  -940.86     0 of 500      0.0%                           -2.503  -2.547 to -2.459
```

Points per game against PubEval are for single money games without the cube, with duplicate dice, as in the [bot ladder](03-bot-ladder.md)'s table, but from one seed and 1,000 games each, and they agree with it (the ladder's table has `td-1ply` +0.519, `td-0ply` +0.387, `heuristic-1ply` +0.185, `heuristic` +0.008 and Random −2.506): the TD bots are far ahead of PubEval, the heuristic is level with it, and Random is 2.5 points a game behind. Win rates in the table are over the 500 matches each bot played, against all five opponents. By pair, from seed 1, the share of matches the first-named bot won:

| First against second | Matches won by the first (of 100) |
|---|---|
| `heuristic` against `pubeval` | 52 |
| `heuristic` against `heuristic-1ply` | 37 |
| `pubeval` against `heuristic-1ply` | 45 |
| `heuristic-1ply` against `td-0ply` | 31 |
| `heuristic-1ply` against `td-1ply` | 23 |
| `td-0ply` against `td-1ply` | 46 |

(Random won none of its 500 matches, in either seed.)

### How stable it is

- **Between seeds.** The same field, 100 matches a pair, from seed 1 and seed 2, rated separately:

  | Bot | Seed 1 (committed) | Seed 2 | Difference |
  |---|---|---|---|
  | `td-1ply` | 2067.8 | 2093.6 | +25.8 |
  | `td-0ply` | 1917.3 | 1861.6 | −55.7 |
  | `heuristic-1ply` | 1612.1 | 1632.9 | +20.8 |
  | `heuristic` | 1459.3 | 1424.0 | −35.2 |
  | `pubeval` | 1381.9 | 1433.2 | +51.3 |
  | `random` | 559.1 | 562.1 | +2.9 |

  No bot moves by more than 56 points. The order is the same in both seeds except for `heuristic` and `pubeval`, which swap: they are level (the heuristic beat PubEval in 52 of 100 matches in seed 1 and in 44 of 100 in seed 2, and in money games the heuristic's interval holds zero), so the ratings do not separate them, and the ladder's order of Random, Heuristic, PubEval, then the TD bots holds for the groups, not within the pair.
- **Within a seed, by size.** Each log split into four blocks of 25 matches a pair, each block rated from the start (8 runs in all): the standard deviation of a bot's rating is 27 to 48 points, and `td-1ply`, `td-0ply`, `heuristic-1ply` and Random keep their order in all 8, while the heuristic and PubEval swap in 2 of them. A run of the 20 to 30 matches a pair that a laptop does in a few minutes therefore separates the groups of bots, not the neighbours. The bots' ratings are also lower in the blocks (`td-1ply` 1,914 against 2,068 for the whole log), because a rating takes time to leave the start: ratings from runs of different lengths are not comparable.
- **By order.** Shuffling the matches of each seed's log 100 times moves a rating by a standard deviation of 16 to 23 points (Random: 6 to 7).
- **The method.** The blocks are the log's matches with `index` in a range of 25, rated by `rate_matches` from a fresh start; the shuffles are `random.Random(k).shuffle` over the results of `rated_results(read_match_log(text))` before `rate_matches`. Both are a few lines on the package's functions.

## The second run: the TD variants (BG-88)

The first report is continued, not replaced, by a run of 14 bots: the six of the first run and the 0-ply and 1-ply bots of the four TD variants (`td-raw-160`, `td-expert-80`, `td-expert-160`, `td-expert-deep`; see [TD Variants Results](20-td-variants-results.md)), 91 pairs of 60 matches (a reduction from 100, to fit two processes in about 40 minutes), from seed 4, dated 2026-12-28: 5,460 matches and 17,682 games in 2,519.7 s with 2 workers. The report holds both runs, and `ratings_run`, which the catalogue shows, is this one.

What a later run with new bots does to the ratings, which this one showed:

- **A bot that joins starts at 1500 with the faster factor, and rating points are all but conserved**, so eight strong bots that rose to 1645 to 1871 took about 2,000 points from the six that were there: `td-1ply` 2068 to 1868, `td-0ply` 1917 to 1684, `heuristic-1ply` 1612 to 1370, `pubeval` 1382 to 1186, `heuristic` 1459 to 1183, `random` 559 to 256. The order and the points per game against PubEval of the six are unchanged; the first report's table above is the historical run 1.
- **Every bot a later run should compare must play it.** A first attempt at this run left Random and Heuristic out, and they stayed at 1459 and 559 while the others fell, which put Heuristic above Heuristic 1-ply: the report keeps the ratings of a bot that did not play, and they are then on an older scale. The run that is committed has all fourteen.
- **PubEval's figures are re-measured from the first run's seed** (`--pubeval-seed 1`), so that the six old bots' numbers are the same games and the new bots' are on the same dice.

## What a rating says

- **Ratings are relative.** Only differences mean something: a lead of 100 points is a 56% chance in a 5-point match (the formula above), a lead of 500 about 78% and one of 1,000 about 93%. The mean stays near 1500, since each match is almost zero-sum, but not exactly: a match between bots whose factors differ is not.
- **A bot that never wins has no equilibrium.** Random lost all of its 500 matches, so the update keeps lowering it; its 559 is where the run left it, and a longer run lowers it further (about 855 after 25 matches a pair, 559 after 100). Its points per game against PubEval (about −2.5) is the better statement of how weak it is.
- **The size of the run counts.** Ratings leave the start slowly (the first report's `td-1ply` has 1,914 after 25 matches a pair and 2,068 after 100), so the report records each run's size, and a leaderboard should say that the ratings are from a run of that size.
- **The ratings are of matches with the cube, not of checker play alone.** The TD bots double, take and drop by the cube strategy and the others by the baseline rule, so a TD bot's rating counts its cube play, which is the strategy's measured advantage (+0.27 points a match over the baseline rule at 0 plies). Money games and the Jacoby rule are never rated; the PubEval column is the money measure.
- **Only bots.** People, money games and outside bots are not rated. An outside bot could join later by playing ladder bots over the Bot API; the format does not stop it, and nothing in M4 or M5 needs it.

## How it is tested

`test_ratings_fibs.py` pins the formula to the hand-worked values above, the ramp, the order dependence (the same results in another order give other ratings), determinism, continuing a run, and two Hypothesis properties: two bots with one factor trade rating points one for one for any results (rating points are conserved), and the two chances of a match add up to one. `test_ratings_report.py` appends runs, writes the JSON and reads it back to the same bytes, and refuses 38 kinds of corrupted document. `test_arena_match_log.py` reads a real small round-robin back, refuses what the writer cannot have written, and reads matches by `order` whatever the lines' order. `test_arena_pubeval.py` checks the tasks and their seeds, that adding a bot changes no other bot's games, and that one worker and two give the same result. `test_arena_ratings_cli.py` runs the command: the table, the golden report `tests/golden/ratings_small_seed1.json` (a seeded 18-match run, byte for byte), the same bytes with one worker and with two, a second log appended to the history, a log rated once, a bot that sat out a run, a log cut short, every refusal, and Ctrl-C. `backgammon_ai` stays at 100% line and branch coverage.

## What BG-63 and BG-71 must know

- **Read `backend/ai/src/backgammon_ai/models/ratings.json` through `backgammon_ai.ratings.read_report`.** It validates the file and raises `InvalidRatingsError` for another version or a damaged one: leave the ratings out, log it, and keep the list working. `report.bot(name)` gives a bot's `BotRating` (`rating`, `matches`, `wins`, `games`, `pubeval`, `history`) or `None`; `report.runs[-1].date` is the report's date.
- **Order of strength.** The report ranks by rating. Heuristic and PubEval are level (their order can swap between runs), so a catalogue may keep the ladder's fixed order for them; a bot with no entry (`heuristic-0ply`, `heuristic-2ply`, `td-2ply`) keeps its place from the ladder.
- **Show a rating as a rating**, with its meaning in the page's text: bots only, relative to 1500, from round-robins of matches to 5 points with the cube, and with its run's size (`runs[-1].matches_per_pair`). Show points per game against PubEval from `pubeval` (`points_per_game`, `low`, `high`, `games`); it is `null` for PubEval and for a bot never measured, and PubEval itself is 0 by definition.
- **A rating is a number between runs of different sizes only with care**, and the neighbours of the ladder are within the noise: do not show a rank-by-rank gap as meaningful where the intervals overlap.
- **Adding a rung** (`td-2ply`) is a round-robin that includes it, rated with `ratings LOG --out ratings.json`, which continues from the file. The catalogue needs no change to its reader.
