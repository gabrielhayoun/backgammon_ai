# Spec: FIBS ratings for bots from round-robins

**File:** `.knowledge/artifacts/tickets/BG-59/spec.md`
**Task ID:** BG-59
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Rate the built-in bots the way backgammon servers do (FR-209, US-23), offline, from a seeded round-robin:
  - **a pure package** `backgammon_ai.ratings` with the FIBS formula, a deterministic update over match results in a given order, and the versioned JSON report with its strict reader and the append of a run to the history (Q001 to Q005);
  - **a reader of the round-robin's match log** in the arena, which gives the results in the log's own `order` (Q006);
  - **a command**, `backgammon-arena ratings LOG`, which rates a log, measures each bot's points per game against PubEval and writes the table and the report (Q007, Q008);
  - **ADR-011** and the first committed report, `backend/ai/src/backgammon_ai/models/ratings.json`, from a real round-robin of the ladder (Q009, Q010).
- **Problem.** M5's bot catalogue and leaderboard (BG-63, BG-71) show a rating for each bot beside its points per game against PubEval. The arena plays the matches (BG-57) but nothing turns them into ratings, and a rating by the formula backgammon players know needs the match length, the order of the matches and a rule for bots that have no history.
- **Goals.** Ratings that repeat from a seed, whatever the number of workers; a file the server reads without the arena; a formula that is the convention of backgammon servers; and no way to rate people, money games or outside bots (ADR-010). No new package and no new dependency.

## Success Criteria

- **S001-FORMULA**: the winning chance is `1 / (1 + 10 ** (-D sqrt(N) / 2000))`, the stake `4 sqrt(N)`, the winner gains the stake times `1 - P` and the loser loses as much, each times the bot's factor; hand-worked cases pin it: equal ratings, a favourite and an underdog, a 1-point and a 9-point match, a newcomer (AC 2).
- **S002-ORDER**: results are applied one by one in the order given; another order gives other ratings, and the order is the log's `order` (AC 3).
- **S003-DETERMINISM**: the same log, date and seed give the same report file byte for byte, with one worker and with several; a small seeded run's expected report is a golden file (AC 3, AC 6).
- **S004-REPORT**: the report holds each bot's rating, matches, wins, games, experience, points per game against PubEval with its 95% interval, and its history; a new run appends and continues; the file is versioned and validated on reading (AC 4, AC 5).
- **S005-ONLY-BOTS**: people, money games and outside bots cannot be rated: a log of money games is refused, a name must be a bot of the arena's registry to be measured, and the docs say so (AC 7).
- **S006-FIRST-REPORT**: the first report is committed beside the champion, from a real round-robin of the ladder in 5-point matches with the cube, with the commands, seeds, sizes and durations recorded, and its stability measured with a second seed (AC 6).
- **S007-QUALITY**: `make check`, `make docs` and `pre-commit` pass; `backgammon_ai` stays at 100% line and branch coverage; ADR-011, the ratings page, the bot ladder, the arena page and the package README follow.

## Requirements Analysis

**Functional Requirements**

- **F001-FORMULA** (`ratings.fibs`): `win_probability`, `stake`, `ramp`, `Rating`, `MatchResult`, `rate_match`, `rate_matches`, `RatingChange`, `RatingOutcome`.
- **F002-REPORT** (`ratings.report`): `RunInfo`, `RunEntry`, `PubEvalResult`, `BotRating`, `RatingsReport`, `add_run`, `report_json`, `read_report`.
- **F003-ERRORS** (`ratings.errors`): `InvalidRatingsError`, `RunAlreadyRatedError`.
- **F004-MATCH-LOG** (`arena.match_log`): `read_match_log`, `rated_results`, `MatchLogDocument`, `LoggedMatch`, `LoggedPair`, `InvalidMatchLogError`.
- **F005-PUBEVAL** (`arena.pubeval`): `tasks_for`, `play_task`, `measure_pubeval`, `chunk_seed`, `PubEvalTask`; `arena.roundrobin.ordered_results`, the ordered map over worker processes that the round-robin and this measure share.
- **F006-COMMAND** (`arena.ratings_cli`): `backgammon-arena ratings LOG [--out PATH] [--date D] [--pubeval-games N] [--pubeval-seed S] [--workers K]`; `ratings` is a reserved bot name, as `roundrobin` and `human` are.

**Non-Functional Requirements**

- **N001-PURE**: `backgammon_ai.ratings` imports the AI package's errors only: no numpy, no I/O, no clock, no random number, no arena.
- **N002-DETERMINISM**: nothing in the report depends on the clock but its date, which is an argument (today's, UTC, by default); the PubEval games come from tasks whose seeds depend on the seed, the bot's name and the task's number alone.
- **N003-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings (PY400); 100% coverage of `backgammon_ai`.

**Dependencies**

- **D001-BG-57**: the round-robin and its versioned JSON log, whose matches carry their `order`.
- **D002-BG-56-BG-58**: the TD bots and the cube strategy that play the first report's matches.
- **D003-DOWNSTREAM**: BG-63 and BG-71 read `ratings.json`; its format is the contract.

**Edge Cases**

- **E001-NEVER-WINS**: a bot that wins no match has no equilibrium rating; the update keeps lowering it. Random is rated, and its entry says where the run left it (Q003).
- **E002-LOG-RATED-TWICE**: the report keeps the log's SHA-256; the same log is refused a second time.
- **E003-SIT-OUT**: a bot of an earlier run that did not play keeps its rating and history.
- **E004-MONEY-LOG**: a log whose matches have no length is refused.
- **E005-UNKNOWN-BOT**: measuring needs the bot in the arena's registry; a log of a bot the registry does not know can still be rated with `--pubeval-games 0`.
- **E006-ORDER-OF-LINES**: the file's lines may be in any order: matches are read by `order`, which must run from 0 without a gap.

**Out of Scope**

- Rating people, money games or outside bots; a live round-robin on the server; the leaderboard and the catalogue (BG-63, BG-71); `td-2ply` in the first report (Q010); changing `.github/`.

## Technical Approach

- **A rating run is a pure function of a log.** The arena plays the matches and writes the log (BG-57); `ratings` reads it. The formula can be tested without a match, redone with another factor without playing one, and the same file feeds every later run.
- **The report is the interface.** A versioned file like the champion's manifest, validated on reading, so that M5's server can refuse a file it does not know and keep working without ratings.
- **Test first (Y415).** The formula's tests are hand-worked values written before the code; the report's reader is tested by a table of corrupted documents.

### Related ADRs

- `ADR-011` (new): the formula, the starting rating, the factor, the update order, offline ratings and the alternatives.
- `ADR-010`: only bots are rated. `ADR-012`: the workers. `ADR-013`: file format conventions.

### Code Quality Considerations

- PY301 (frozen, slotted values), PY302 (pure functions), PY105 (names), PY400 (reST docstrings), PY507 (custom exceptions), Y414 (a Hypothesis invariant), Y404 and Z400 (the report is validated at its boundary, not trusted).

## Detailed Component Design

### The formula

For a match to `N` points between a bot rated `R_w` and one rated `R_l`, with `D = R_w - R_l` (before the match):

- `P = 1 / (1 + 10 ** (-D sqrt(N) / 2000))`, the winner's chance;
- `stake = 4 sqrt(N)`;
- winner: `+ f_w * stake * (1 - P)`; loser: `- f_l * stake * (1 - P)`, with `f` the bot's factor (Q003).

By hand: at equal ratings and `N = 1` the stake is 4 and each side moves 2; at `N = 9` the stake is 12 and each moves 6; at `D = 200`, `N = 9`: `P = 0.66614`, the favourite gains 4.006 and the underdog 7.994. A newcomer (factor 5) that wins its first match to 1 point against another newcomer moves 10.

### The components

- **C001-RATING**: `Rating(rating=1500.0, matches=0, wins=0, games=0, experience=0)`, a frozen value; `MatchResult(winner, loser, length, games=1)` validates itself.
- **C002-UPDATE**: `rate_match(ratings, result)` returns a new mapping and the `RatingChange`; `rate_matches(results, start=None)` folds it over the results in order and returns the ratings and every change.
- **C003-REPORT**: `RatingsReport(runs, bots)`; `add_run(previous, run, outcome, pubeval)` adds the run, rounds ratings to two decimals, appends each playing bot's `RunEntry(date, seed, matches, wins, before, after)`, keeps the others, ranks best first; `report_json` and `read_report` are inverse and strict.
- **C004-LOG-READER**: `read_match_log(text)` validates the log's version, its fields, its names, its winners and its numbering; `rated_results(log)` gives `MatchResult`s by `order`.
- **C005-MEASURE**: `measure_pubeval(bots, games, seed, registry, workers)`: tasks of 100 games with seeds of their own, played over workers, read in order, pooled; points per game and the interval over the pairs, to three decimals.
- **C006-COMMAND**: reads the log and the report at `--out` if there is one, rates, measures, adds the run, prints the table and writes the file; exit 0, 2 for a usage error or an input that cannot be rated, 130 after Ctrl-C (nothing written).

### The report (format `backgammon-bot-ratings`, version 1)

```json
{
  "format": "backgammon-bot-ratings",
  "version": 1,
  "start_rating": 1500.0,
  "runs": [
    {"date": "2026-12-25", "seed": 1, "length": 5, "crawford": true, "max_cube": 64,
     "duplicate": true, "matches_per_pair": 100, "matches": 1500, "games": 5100,
     "log_sha256": "...", "bots": ["random", "heuristic", "..."]}
  ],
  "bots": [
    {"name": "td-1ply", "rating": 1990.0, "matches": 500, "wins": 400, "games": 1700,
     "experience": 2500,
     "pubeval": {"games": 2000, "wins": 1300, "seed": 1, "points_per_game": 0.519,
                 "low": 0.484, "high": 0.555},
     "history": [{"date": "2026-12-25", "seed": 1, "matches": 500, "wins": 400,
                  "before": 1500.0, "after": 1990.0, "change": 490.0}]}
  ]
}
```

`pubeval` is `null` for a bot never measured, and for PubEval itself (0 by definition). Bots are best rated first; each bot's history adds up to its totals and ends at its rating, and the reader checks it.

## Testing Strategy

- **U001-FORMULA** (`test_ratings_fibs.py`): the hand-worked values above; the ramp; validation; the order dependence; determinism; continuing a run; a Hypothesis property that two bots with one factor trade rating points one for one for any results, and that the two chances of a match add up to one.
- **U002-REPORT** (`test_ratings_report.py`): the first run, the append and continue, the PubEval replacement, a log rated once, the JSON written the same and read back, and a table of 38 corrupted documents the reader refuses.
- **U003-LOG** (`test_arena_match_log.py`): the reader on a real small round-robin; 24 refusals; a log cut short that lists a bot that has not played; matches read by `order` whatever the lines' order.
- **U004-PUBEVAL** (`test_arena_pubeval.py`): the tasks, their seeds, adding a bot changes no other bot's tasks, the same result with one worker and with two, pooling over tasks, an agent and an unknown bot refused.
- **U005-COMMAND** (`test_arena_ratings_cli.py`): the table, no file without `--out`, the golden report byte for byte (`golden/ratings_small_seed1.json`), a log cut short, one worker and several the same bytes, a second log appended, a log rated once, a bot that sat out, the usage errors, Ctrl-C.
- **M001-MANUAL**: the first report's round-robins and the command (Results).

## Risk Assessment

- **R001-ORDER**: a different order gives other ratings by about a dozen points; the report says so and the stability section of the ratings page measures it.
- **R002-RANDOM**: a bot that never wins has no equilibrium (E001); the PubEval column says how weak it is.
- **R003-PLATFORM-DIGITS**: the maths library may differ in the last digit between platforms; ratings are rounded to two decimals, so files agree unless a rating falls on a rounding edge.

## Open Questions

Every question is decided.

### Q001-WHERE-IT-LIVES

**Decision:** `backgammon_ai.ratings` for the formula, the update and the report (pure), and the arena for what touches the arena's files and processes: `arena/match_log.py`, `arena/pubeval.py`, `arena/ratings_cli.py`. The ratings import the package's errors only; the arena imports the ratings, never the reverse (a module in `ratings` that read the arena's log would make a cycle).
**Rationale:** the ticket's own path; the server reads the report through `backgammon_ai.ratings` without importing the arena.

### Q002-THE-FORMULA

**Decision:** FIBS's, as in ADR-011: `P = 1 / (1 + 10 ** (-D sqrt(N) / 2000))`, stake `4 sqrt(N)`, the change the stake times what the result differed from the chance, computed with a tanh so that no difference overflows. The two sides' changes are scaled by their own factors.
**Rationale:** the convention of backgammon servers, checked against the published FIBS figures (a 200-point lead in a 9-point match wins 66.6%; the stake of a 3-point match is 6.9).

### Q003-THE-FACTOR

**Decision:** FIBS's ramp counted in match points: the factor is `5 - 4 * min(experience, 400) / 400`, where a bot's experience is the total length of the matches it has been rated on. It is in the report, and a later run continues it.
**Rationale (measured):** the ratings that the whole of seed 1's log (1,500 matches, Q009) gives with the ramp and with a constant factor of 1, 2 and 5, and the standard deviation of each rating over 100 random orders of the same matches:

| Factor | td-1ply | td-0ply | heuristic-1ply | heuristic | pubeval | random | order sd (all but random) |
|---|---|---|---|---|---|---|---|
| the ramp (5 down to 1 over 400 points) | 2068 | 1917 | 1612 | 1459 | 1382 | 559 | 16 to 23 |
| constant 1 | 2022 | 1877 | 1601 | 1455 | 1381 | 664 | 15 to 22 |
| constant 2 | 2146 | 1945 | 1638 | 1499 | 1364 | 409 | 29 to 42 |
| constant 5 | 2286 | 1979 | 1644 | 1634 | 1384 | 74 | 63 to 81 |

A larger constant reaches further but multiplies the order dependence by two to four. The ramp, once its 400 points are spent (80 matches of 5 points), has the noise of a constant 1, and for a run of this size it agrees with it, to within that noise, for every bot that wins matches; it differs for Random, which never wins, in the first steps. It is chosen because it is FIBS's own device, with constants that are not ours to tune, and because a bot that joins in a later run (`td-2ply`, Q010) starts with a faster factor, as a newcomer does. Random's rating depends on the factor because it never wins (E001): the number is where the run left it.
**Rejected:** a constant (above); a factor tuned to the data (the ramp's constants are FIBS's, and a fit to a few hundred matches would be fitted to noise); a ramp counted in matches (a 1-point match and a 25-point one are not the same experience).

### Q004-STARTING-RATING-AND-ROUNDING

**Decision:** 1500, and ratings are rounded to two decimals when a run is added to a report (the report's stored values, and so what a later run continues from); points per game to three.
**Rationale:** FIBS's start; a report read and written again is the same bytes (S003), and the rounding hides last-digit differences of the maths library (R003).

### Q005-UPDATE-ORDER

**Decision:** the log's `order`: the schedule's, round by round, the pairs shuffled by the seed (BG-57), one update per match. The order of the lines in the file never counts: the reader sorts by `order`.
**Rationale:** the order is part of the seed's result; the schedule gives about as many matches in each pair at any point, so a log cut short by Ctrl-C is rated fairly.

### Q006-THE-LOG-READER

**Decision:** the arena has a strict reader of the round-robin's JSON (version 1): exactly the fields the writer writes, bots listed, a winner who played, `order` from 0 without a gap, a length (a money log is refused). It also reads a series command's log of matches, which holds one pair. It lives in the arena (`match_log.py`), beside the writer in `match_report.py`.
**Rationale:** the ticket says the ratings read the log in `order`; a reader that checks the writer's format is the other half of BG-57's contract.

### Q007-THE-COMMAND

**Decision:** `backgammon-arena ratings LOG`, a command of its own that rates a log, instead of the ticket's proposed `rate BOT...` that would play the round-robin too. `--out PATH` continues from the file and writes it back; without it nothing is written. The round-robin is played by `roundrobin ... --json LOG`, so the two commands compose, and the log can be kept, rated with other options, or replayed.
**Rationale:** a rating run is cheap and a round-robin is not; separating them lets the rating be redone (another date, another report) from a log without playing a match, and keeps every option of the round-robin in one place. The seed of a rating run is the log's.

### Q008-POINTS-PER-GAME-AGAINST-PUBEVAL

**Decision:** 2,000 single money games without the cube, with duplicate dice, per rated bot (`--pubeval-games`, 0 to skip), in tasks of 100 games with seeds of their own, from `--pubeval-seed` (the log's seed by default); the report holds the wins, points per game and the 95% interval over the pairs, as the ladder page's table does. PubEval itself has no entry (0 by definition).
**Rationale:** the ticket's floor of 2,000; the same measure and interval as the bot ladder's table and the gate (BG-31, BG-55); tasks make it parallel with the number of workers not showing in the result.

### Q009-THE-FIRST-REPORT

**Decision:** `random`, `heuristic`, `pubeval`, `heuristic-1ply`, `td-0ply` and `td-1ply`; 100 matches to 5 points for each of 15 pairs, with the cube and duplicate dice, seed 1 (1,500 matches, 18 minutes with four workers); a second round-robin of seed 2 only measures stability and is not committed. Each bot but PubEval plays **1,000** duplicate-dice money games against PubEval, with two workers, not the command's default of 2,000: the owner asked to spare the CPU while the measure was run (a deviation from the ticket's floor of 2,000, recorded in the results; the interval is about 40% wider). Stability is measured without playing more: the two seeds, blocks of 25 matches a pair of each log, and 100 shuffles of each log's order.
**Rationale:** the sizes the budget allows; enough that the ratings of the ladder's middle rungs settle to within a few tens of points (the ratings page measures how they move with the size).

### Q010-NO-TD-2PLY

**Decision:** `td-2ply` is not in the first report. A match of it takes minutes (a game is 10 to 20 s of one processor), so a round-robin with it would take hours, and a short one would give it a rating that is still in the ramp. It joins by a later run, which continues from the ratings in the file.
**Rationale:** the ticket says to include it only if the budget allows. `heuristic-0ply` and `heuristic-2ply` are not in the first report either: the catalogue's ladder (BG-63) lists the rungs, and a bot with no rating keeps its place from the ladder's fixed order.

### Q011-THE-DATE

**Decision:** `--date YYYY-MM-DD`, today's (UTC) by default; the only thing in a report that depends on the clock.
**Rationale:** the history records when each run was made (DATA-07); the tests and the committed run pass it, so the file repeats.

### Q012-SHARED-FILES

`.github/` is untouched. `pyproject.toml` is unchanged: the AI contracts' import rules already cover the new package (it imports no framework and no numpy). `roundrobin.py` gains `ordered_results`, the ordered map the round-robin already used, now shared; its behaviour and its tests are unchanged.

## Files

`backend/ai/src/backgammon_ai/ratings/` (new: `__init__.py`, `errors.py`, `fibs.py`, `report.py`), `backend/ai/src/backgammon_ai/arena/` (new: `match_log.py`, `pubeval.py`, `ratings_cli.py`; changed: `cli.py`, `registry.py`, `roundrobin.py`, `__init__.py`), `backend/ai/src/backgammon_ai/models/ratings.json` (new), `backend/ai/tests/` (new: `test_ratings_fibs.py`, `test_ratings_report.py`, `test_arena_match_log.py`, `test_arena_pubeval.py`, `test_arena_ratings_cli.py`, `ai_test_ratings.py`, `golden/ratings_small_seed1.json`; changed: `test_arena_registry.py`, `test_arena_package.py`), `.knowledge/artifacts/architecture/ADR-011-fibs-rating-for-bots.md` (new) and `architecture.md`, `.knowledge/03-ai/15-ratings.md` (new) with `index.md`, `03-bot-ladder.md` and `04-arena.md`, `backend/ai/README.md`, this spec and the plan.

## Results

The commands, sizes, durations and the stability measurement are in `.knowledge/03-ai/15-ratings.md`, "The first report". In short, from `roundrobin random heuristic pubeval heuristic-1ply td-0ply td-1ply --matches 100 --length 5 --cube --duplicate --seed 1` (1,500 matches, 1,065 s with four workers) and `ratings LOG --pubeval-games 1000 --workers 2` (1,033 s):

| Bot | Rating | Matches won | Points per game against PubEval | 95% interval |
|---|---|---|---|---|
| `td-1ply` | 2067.81 | 412 of 500 | +0.512 | +0.431 to +0.593 |
| `td-0ply` | 1917.29 | 376 of 500 | +0.410 | +0.329 to +0.491 |
| `heuristic-1ply` | 1612.14 | 272 of 500 | +0.144 | +0.066 to +0.222 |
| `heuristic` | 1459.25 | 225 of 500 | +0.013 | -0.070 to +0.096 |
| `pubeval` | 1381.90 | 215 of 500 | 0, by definition | |
| `random` | 559.14 | 0 of 500 | -2.503 | -2.547 to -2.459 |

**Stable:** a second seed moves no rating by more than 56 points and keeps the order but for the heuristic and PubEval, which are level (S006); the order of the matches alone moves a rating by 16 to 23 points (standard deviation).

**Deviations from the acceptance criteria:**
- The command is `backgammon-arena ratings LOG`, which rates a round-robin's log, not the ticket's proposed `rate BOT...` that would also play it (Q007).
- The report holds the points per game against PubEval over **1,000** games a bot, not the ticket's at least 2,000: the owner asked to spare the CPU for the run (the command's default stays 2,000; Q009).
- The first report has six bots, without `td-2ply` (Q010), as the ticket allows.
- The ticket's "the ladder order Random, Heuristic, PubEval, TD matches the ratings' order" holds for the groups; the heuristic and PubEval are level, and their order in the ratings can swap between seeds (the ladder page already placed them level).
- The report records the ramp's constants beside the starting rating (`ramp_start`, `ramp_points`), which the ticket does not ask for: a later change of the factor cannot silently continue an old report.
