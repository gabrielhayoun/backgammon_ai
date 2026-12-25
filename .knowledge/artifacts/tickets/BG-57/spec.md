# Spec: Arena matches to n points with the cube, and round-robins

**File:** `.knowledge/artifacts/tickets/BG-57/spec.md`
**Task ID:** BG-57
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Let the arena play what ratings are about, matches, without touching BG-31's money games:
  - **rules from flags** (Q003): `--length N` plays matches to N points with the Crawford rule, `--cube` lets the bots double up to `--max-cube`, and `--jacoby` turns the Jacoby rule on in money games; every rule comes from the engine's `MatchDecider`;
  - **matches as a unit** (Q004, Q005): one `play_session` loop plays a money game or a whole match; duplicate dice give the two matches of a pair the same dice by game number, with the sides swapped; the report gives matches won with a Wilson interval, points per match with its interval over pairs, and the games played;
  - **a round-robin** (Q006, Q007): `backgammon-arena roundrobin BOT...` plays every pair of the listed bots, over worker processes, in a schedule that depends only on the seed, and prints a table by pair and a ranking;
  - **a machine-readable report** (Q008): `--json PATH` writes every match, in schedule order, in a versioned file, for BG-59.
- **Problem.** BG-31 plays single money games without the cube: the right measure of checker play, and no use for what FIBS ratings (BG-59) and the cube strategy (BG-58) measure, which is whole matches with a cube. It also plays one pair of bots at a time, in one process.
- **Goals.** Matches that cannot differ from the product's (the decider decides every rule); reports that repeat byte for byte from a seed, whatever the number of workers; BG-31's invocations unchanged.

## Success Criteria

- **S001-RULES**: `--length N` plays matches to N points, `--cube` lets bots double, up to a maximum cube of 64 unless `--max-cube` says otherwise; Crawford and post-Crawford games come from the engine, and the arena reaches no rule of its own (AC 1, Q003).
- **S002-CUBE-DECISIONS**: the bots' `cube_action` and `respond_double` are asked at every cube decision the engine allows; nobody resigns (AC 2, Q009).
- **S003-DUPLICATE**: `--duplicate` plays pairs of matches with the same dice by game number and the sides swapped; the report gives matches won with a Wilson interval, points per match with its interval over pairs, and the games played (AC 3, Q004, Q005).
- **S004-ROUND-ROBIN**: `backgammon-arena roundrobin BOT...` plays every pair for a number of matches, in a schedule that depends on the seed alone, over a number of worker processes; the same seed gives the same report, with one worker or several (AC 4, Q006, Q007).
- **S005-JSON**: `--json PATH` writes every match: bots, sides, scores, games and winner (AC 5, Q008).
- **S006-GOLDEN**: BG-31's invocations print the same reports as before, checked against golden files made by the code before this ticket (AC 6, UAT-13, Q011).
- **S007-THROUGHPUT**: throughput of matches with the cube and of the round-robin's workers is measured and recorded here (AC 7, N002); Ctrl-C reports what has finished.
- **S008-QUALITY**: `make check` and `make docs` pass; the AI package stays at 100% line and branch coverage; the arena page, the bot ladder and the package README are updated.

## Requirements Analysis

**Functional Requirements**

- **F001-SESSION** (`arena/games.py`): `play_session(white, black, *, settings, rolls, observer=None, most_steps=MOST_STEPS) -> tuple[GameWon, ...]` plays a session from a created match: one game for a money session, every game up to `MatchWon` for a match. `rolls(game)` gives the dice function of the game numbered `game` from 0. `play_game` keeps its signature and gains `settings`.
- **F002-SERIES-RULES** (`games.py`): `Series` gains `settings: MatchSettings = ARENA_SETTINGS`, a money session's rules, so that money games can have the cube (Q003).
- **F003-MATCHES** (`arena/matches.py`): `MatchSeries(matches, seed, duplicate=False, settings)`, `MatchRecord`, `MakeSeats`, `play_unit` and `play_matches`; `match_dice_source(seed, unit, game)` and `unit_bot_source(seed, unit, position)`.
- **F004-MATCH-REPORT** (`arena/match_report.py`): `MatchSummary`, `summarize_matches`, `format_match_report`, `PlayedMatch`, `Pairing`, `MatchLog` and `matches_json`.
- **F005-ROUND-ROBIN** (`arena/roundrobin.py`): `RoundRobin`, `pair_seed`, `schedule`, `play_round_robin`, `standings`, `format_round_robin`.
- **F006-COMMANDS** (`arena/cli.py`, `arena/options.py`, `arena/roundrobin_cli.py`): the options of Q003 on both commands, `--json`, and `roundrobin` with `--workers`.
- **F007-DOCS**: the arena page, the bot ladder, the AI package's README, the chapter index.

**Non-Functional Requirements**

- **N001-REPRODUCIBLE**: the same seed gives byte-identical text reports and JSON files, from any number of workers. Nothing in a report depends on the clock, the machine or the order in which workers finish; timings go to standard error.
- **N002-SPEED**: see Q012 for the measurements.
- **N003-PURE-ENGINE**: the engine is not changed; the arena drives matches through `MatchDecider`.
- **N004-NO-NEW-DEPENDENCIES**: the standard library and the engine; numpy is not in the lockfile and is not added.
- **N005-QUALITY**: mypy `--strict`, ruff, import-linter; reST docstrings (PY400, PY401); 100% coverage of the AI package; tests at most a few seconds each (Z305).

**Dependencies**

- **D001-BG-12**: `MatchDecider`, `MatchSettings` (default maximum cube 64, PRD OQ-13), Crawford and Jacoby, `GameWon`.
- **D002-BG-31**: the arena's loop, seats, registry, statistics and report.
- **D003-BG-32-BG-33**: the baseline cube rule that Heuristic and PubEval share, in `policies/cube_baseline.py`.
- **D004-ADR-012**: the spawn start method for worker processes; the seat contract; resignation answers.
- **D005-DOWNSTREAM**: BG-58 measures `CubeStrategy` with `Series(settings=...)` and `MatchSeries`; BG-59 reads the JSON and plays `roundrobin` for the ratings; BG-55 gates with duplicate dice.

**Edge Cases**

- **E001-TIED-OPENING**: every game of a match opens as before: a tie is rolled again, from the same game's dice.
- **E002-CRAWFORD**: the game after a side first reaches N-1 points has no cube; the next games have it again. A 1-point match has no Crawford game (the engine's rule).
- **E003-OVERSHOOT**: a gammon or a cube can take a side past N: the winner's score is at least N, the loser's below N. "The scores add up to the length" is therefore stated as: each side's score is the sum of the points of the games it won, the winner's is at least N and the loser's is below it.
- **E004-ODD-PAIRS**: `--duplicate` with an odd number of matches is a usage error, as it is for games.
- **E005-INTERRUPT**: Ctrl-C reports the units finished; a unit is a match, or the two matches of a duplicate pair, so no pair is ever half played. In a round-robin the units finished are a prefix of the schedule.
- **E006-AGENT-BOTS**: `claude` can play a series (as it can play games), but a round-robin refuses it: a remote model cannot repeat from a seed (N001).
- **E007-SAME-NAME**: a bot against itself is labelled `(1)` and `(2)` as before, in the report and in the JSON; a round-robin refuses a bot listed twice.

**Out of Scope**

- Resignations (Q009); people at the terminal in matches or with the cube (Q010); the ratings (BG-59); a cube strategy (BG-58).
- Changing the engine, the policies or the process pool; adding a package.

## Technical Approach

- **One loop.** `play_session` is `play_game`'s loop with a session that does not end after one game. A money game is a session of one game; a match is a session until `MATCH_OVER`. The same function answers "how do the arena's cube and Crawford behave": as the decider says (ADR-004).
- **Units are independent.** The dice of a game come from `"{seed}/dice/{unit}/{game}"`, and a unit's bots are built from `"{seed}/bot/{unit}/{position}"`: a unit's result never depends on another's, on the order they ran in or on the worker that ran them (N001). That is also what lets a round-robin pair be replayed alone with the series command and the pair's seed.
- **Test first (Y415).** The loop on scripted seats (a cube turn, a dropped double, a gammon, the Crawford game), then properties on generated matches (scores, Crawford, mirrored duplicates), then the report, the schedule, the command lines, the golden files.

### Related ADRs

- `ADR-004`: matches are event-sourced and the decider decides; the arena never reimplements a rule.
- `ADR-012`: spawned workers; the `Policy` and `Agent` contracts; policies are stateless, so a bot rebuilt per unit plays as the bot built once.
- `ADR-011` (BG-59) will record the rating formula that consumes this ticket's report.

### Code Quality Considerations

- Y103 (settings, seat factories and the registry are injected), Y220 (one loop), PY302 (frozen, slotted value objects), PZ113 (the pool is used from synchronous code only), Y414 (properties), Y406 and Z304 (determinism), PY601 (throughput measured before any optimisation).

## Detailed Component Design

- **C001-SESSION** (`games.py`): `_new_session(settings)` (cached) creates the match; the loop is `play_game`'s. After a `GameWon` the step counter restarts (`most_steps` bounds a game, not a match) and `rolls` gives the next game's dice. A money session returns after its game; a match when the state is `MATCH_OVER`.
- **C002-MATCHES** (`matches.py`):
  - `MatchRecord(index, first, winner, first_score, second_score, games)`; `games` are `GameRecord`s numbered from 0 in the match, `first` the colour the first seat plays in every game of the match.
  - `play_unit(make_seats, series, unit)` builds the unit's seats once, then plays one match (`index = unit`), or two with duplicate dice (`index = 2*unit`, `2*unit + 1`, the first seat White in the even one). `play_matches` yields the units in order.
- **C003-MATCH-REPORT** (`match_report.py`): the statistics of Q005; the text of one series; `MatchLog` with `matches_json` (Q008).
- **C004-ROUND-ROBIN** (`roundrobin.py`): the schedule (Q006), the pool (Q007), `standings` (Q010 of the ranking, Q011 below) and the text of a run.
- **C005-COMMANDS**: `arena/options.py` holds the options both commands share; `cli.py` dispatches on the first argument (`roundrobin` is reserved in the registry) and keeps BG-31's command; `roundrobin_cli.py` is the new one.

## Testing Strategy

- **U001-SESSION**: forced decisions never reach a seat; a tied opening is rolled again within a match; scripted seats that double and take or drop; a dropped double scores the cube before the double; a gammon at the cube scores double; Crawford; `most_steps` bounds one game of a match; the observer sees every event.
- **U002-PROPERTIES** (Hypothesis on generated matches between cube-happy random bots): each side's score is the sum of its games' points; the winner has at least N and the loser fewer; no game but the last ends the match; no cube is offered in the Crawford game; games score at most 3 times the maximum cube; a duplicate pair between two copies of a deterministic bot mirrors, so each pair sums to zero.
- **U003-MATCH-SERIES**: validation; units; the colours swap by match; the seed fixes the matches; a unit does not depend on the units around it; the dice of a pair's games match by game number.
- **U004-REPORT**: tallies, intervals over matches and over pairs, the text, the JSON's exact bytes on a hand-built log.
- **U005-ROUND-ROBIN**: pair seeds; the schedule (every pair, once a round, a seeded order, independent of the bots listed after); results with one worker and with two are equal; a pair equals the series command with the pair's seed; refusals; an interrupted run reports its prefix.
- **I001-GOLDEN**: BG-31's reports, from files generated before the change.
- **I002-COMMANDS**: smoke runs of both commands, twice identical; the JSON file; usage errors.
- **I003-MANUAL** (recorded): the round-robin of Random, Heuristic and PubEval in 5-point matches with the cube; Heuristic against PubEval with duplicate dice.

## Risk Assessment

- **R001-BG-31-CHANGES**: a refactor of the shared loop changes a game. Mitigation: golden files generated from the code before the change, for a plain and a duplicate run.
- **R002-WORKER-STARTUP**: spawning costs a second or so per worker. Mitigation: one worker runs in-process; the default number of workers is capped by the number of units.
- **R004-IMPORT-CONTRACT**: BG-31's contract forbade the whole arena to import `concurrent` and `multiprocessing`, and the ticket asks for worker processes. Mitigation: the contract is split in two in `pyproject.toml`: the whole arena still imports neither the policy agent nor the decision pool, and only `backgammon_ai.arena.roundrobin` may import `concurrent` and `multiprocessing` (two ignored imports, named). Flagged in the hand-off, since it changes an architecture contract.
- **R003-ORDER-LEAKS**: a result depends on which worker finishes first. Mitigation: results are read in schedule order; units share nothing; a test compares one worker with two.

## Open Questions

Every question is decided.

### Q001-SERIES-TYPES
**Decision:** `Series` (games) keeps its meaning and gains `settings`, which must be a money session; matches get their own `MatchSeries(matches, seed, duplicate, settings)` with a match's settings. `GameRecord` is unchanged and is also a match's per-game record.
**Rationale:** a count of "games" that means matches when a flag is set would be a trap in the library; the command line, where the ticket's example says `--games 100` with `--length 5`, accepts `--matches` as the same option.
**Impact:** BG-31's tests and callers are untouched.

### Q002-COUNTS
**Decision:** `--games N` and `--matches N` are one option: the units to play, games without `--length`, matches with it. Defaults: 100 games, and 20 matches for a series or per pair of a round-robin. With `--duplicate` the count is even.
**Rationale:** matches are about six games each, and a bot such as PubEval plays about ten games a second.

### Q003-RULES-FROM-FLAGS
**Decision:**
- `--length N`: matches to N points (N at least 1), with the Crawford rule, as the server's matches (`views.py`); without it, money games.
- `--cube`: the cube may be turned, up to `--max-cube M` (a power of two, 64 by default: BG-12's default, PRD OQ-13); without `--cube` the maximum is 1, as BG-31.
- `--jacoby`: the Jacoby rule, only for money games with the cube (without the cube it would make gammons count for nothing, and the engine refuses it in matches); off by default, so that gammons count as BG-31 says.
- `--max-cube` and `--jacoby` without `--cube` are usage errors.

**Rationale:** the engine's `MatchSettings` is the only description of rules; the flags build one. The maximum is a flag so that a measurement can set another (BG-58).

### Q004-DICE-AND-BOTS-BY-UNIT
**Decision:**
- A match's dice for game `g` of unit `u` come from `random.Random(f"{seed}/dice/{u}/{g}")`, as BG-31's games draw from `f"{seed}/dice/{u}"`. With duplicate dice the unit is the pair `index // 2`: both matches draw each game's dice from the same source, the same colour opens both and gets the same rolls, and the seats swap colours.
- A unit's bots are built from `random.Random(f"{seed}/bot/{u}/{position}")` when the unit starts (`MakeSeats`). BG-31's games keep building their bots once per run, so that its reports do not change.

**Rationale:** a game is a different position once the two matches diverge, so equal dice by game number is as far as duplicate dice go, in matches as in games. Independent units are what make the round-robin parallel and reproducible, and what let any unit be replayed alone.
**Impact:** a bot's `build` runs once per unit; a builder that loads weights should cache them per process (BG-56). A series with `--length` and a round-robin pair with the same seed play the same matches.

### Q005-MATCH-STATISTICS
**Decision:** read from the first seat's side, over the matches played:

| Number | Computed as | Interval |
|---|---|---|
| Matches won, win rate | the matches the first bot won, over the matches | Wilson over the matches (conservative with duplicate dice, as for games) |
| Points per match | the mean of +1 for a match won and -1 for one lost, which is `2 * win rate - 1` | normal approximation over the units: the matches, or the pairs with duplicate dice, each pair counting the mean of its two matches |
| Game points per match | the mean of the first bot's game points minus the second's, which is the difference of the final scores | the same |
| Games | the games played, and per match | none |

**Rationale:** the unit of a match is its result, not its games: the games of a match depend on each other through the score, the Crawford rule and the cube. A points-per-game interval over the games of matches would claim independence they do not have, so the report gives points per game only as the arena already does for money games (with the cube, where games are independent), and per match for matches. The match result is what a match equity table and a rating are about. Game points per match say by how much matches are won, and a cube strategy's value shows in them.
**Impact:** BG-58 reads points per match and its interval for matches, and points per game for money games with the cube.

### Q006-SCHEDULE
**Decision:** a round-robin of the bots `b0 ... bk-1` has the pairs `(bi, bj)`, `i < j`, in the order listed, the earlier named bot first. A pair plays `matches` matches: `units = matches` units, or `matches / 2` with duplicate dice. The schedule is round by round: round `r` holds unit `r` of every pair, the pairs in an order shuffled by `random.Random(f"{seed}/schedule/{r}")`. A pair's seed is `random.Random(f"{seed}/pair/{first}/{second}").getrandbits(31)`, which depends on the names, so adding a bot to the list changes no other pair's matches.
**Rationale:** BG-59 updates ratings sequentially in schedule order, so the order is part of the result and must be fixed by the seed; shuffling the pairs within a round keeps one pair from always updating first; a round holds every pair, so an interrupted run has about as many matches in each pair.

### Q007-PARALLELISM
**Decision:** a unit is a task. One worker runs the tasks in-process; more spawn a `ProcessPoolExecutor` (ADR-012's start method), whose workers ignore SIGINT, and the parent reads the results in schedule order. A worker resolves the bots' names in the built-in `REGISTRY` and builds each unit's bots from the unit's sources, so what a worker computes depends on the task alone. `--workers` defaults to the processors this process may use, at most one per unit. A custom registry (tests, embedders) needs one worker, which the command says.
**Rationale:** `PolicyPool` runs single decisions under a deadline from an event loop; a unit is seconds of synchronous play, so a plain executor is the simpler tool. Reading in order keeps the report independent of who finishes first, and makes an interrupt a clean prefix.

### Q008-JSON-REPORT
**Decision:** `--json PATH` writes version 1 of one document for a series (one pair) or a round-robin:

```json
{
  "version": 1,
  "seed": 1,
  "length": 5,
  "crawford": true,
  "jacoby": false,
  "max_cube": 64,
  "duplicate": true,
  "matches_per_pair": 20,
  "bots": ["random", "heuristic"],
  "pairs": [
    {"first": "random", "second": "heuristic", "seed": 1234567}
  ],
  "matches": [
    {"order": 0, "first": "random", "second": "heuristic", "index": 0, "white": "random", "winner": "heuristic", "first_score": 1, "second_score": 5, "games": 3}
  ]
}
```

`matches` are in schedule order and hold everything BG-59 needs: `index` is the match's number within its pair, `white` the bot that played White, `winner` a name, the scores the final scores, `games` the games played. One line per match; no timing, no machine data. The text is `json.dumps` of each part, so equal runs give equal bytes. `length` is `null` for money games, which a series with the cube does not write: `--json` needs `--length`.
**Rationale:** versioned so BG-59 can refuse another; flat and ordered because the order is the result (Q006).

### Q009-NO-RESIGNATIONS
**Decision:** nobody resigns, as in BG-31: the policy bots never offer, and the answer to an offer is never asked because none is made. The bots' `cube_action` and `respond_double` are asked at every cube decision, by `policy_decision`, which is what the arena's seats already call; the bots that have only the baseline rule give the baseline's answers.

### Q010-HUMAN-AND-RESERVED-NAMES
**Decision:** a person at the terminal plays single money games without the cube, as before: `human` with `--length`, `--cube` or `--jacoby` is a usage error. `roundrobin` joins `human` as a name no bot may take, since it is the command's first argument.
**Rationale:** the terminal's narration has no words for the cube or the match score yet; nothing in M4 needs a person to play matches here.

### Q011-RANKING-AND-GOLDEN
**Decision:** the ranking orders bots by their share of the matches they played (all pairs pooled), ties in the order listed; each row gives the matches won, the Wilson interval and points per match with its interval over units, so that bots whose intervals overlap are visibly not separated. BG-31's invocations are pinned by two golden files made from the code before this ticket: `heuristic random --games 200 --seed 1` and `heuristic pubeval --games 100 --seed 3 --duplicate` (the 1,000-game run of UAT-13 takes ten seconds and was compared by hand, Q012).

### Q012-THROUGHPUT
**Decision:** measured, not optimised (PY601): the arena is not where the time goes (the engine's move generation is, as the arena page's profile shows), and matches add nothing to it but the cube's few doublings; the workers are the speed-up.
**Result:** see "Measurements".

## Measurements

On a 14-processor laptop at a load average of 4 to 6 (`uv run backgammon-arena ...`; the timing is the command's own line on standard error):

| Run | Result |
|---|---|
| `heuristic pubeval --length 5 --games 100 --seed 2` (no cube) | 586 games in 6.1 s: 16.4 matches per second |
| the same with `--cube` | 675 games in 6.4 s: 15.6 matches per second |
| `roundrobin random heuristic pubeval --length 5 --cube --matches 100 --seed 2`, 1 worker | 300 matches (1,000 games) in 9.3 s |
| the same with 2 workers | 4.9 s |
| the same with 4 workers | 2.7 s |
| the same with 14 workers | 3.3 s (start-up of fourteen interpreters, about a second, dominates a run this short) |
| `roundrobin ... --matches 40 --duplicate --seed 1` with the default workers (14) | 120 matches (390 games) in 2.1 s |

- The JSON logs of the 1-, 2-, 4- and 14-worker runs are equal byte for byte (`cmp`).
- BG-31's `heuristic random --games 1000 --seed 1` prints the same report as before (compared with the output of the code before this ticket: identical), in 9 s as before.
- The cube costs little with the built-in bots because they double only in clearly won races: 6.75 games a match with it, 5.86 without.

**Manual runs** (outputs saved by the implementer): the round-robin of Random, Heuristic and PubEval in 5-point matches with the cube, 40 matches a pair with duplicate dice (Random lost all 80 of its matches; Heuristic won 19 of 40 against PubEval, points per match -0.050 with an interval from -0.351 to +0.251, so the two are not separated), and Heuristic against PubEval, 40 matches with duplicate dice (18 wins to 22, points per match -0.100, interval -0.445 to +0.245 over 20 pairs).
