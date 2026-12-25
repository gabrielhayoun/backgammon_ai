# ADR-011: FIBS rating for bots

**Status**: Accepted

**Date**: 2026-12-25

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-010](ADR-010-guest-only-identity.md) (only bots are rated: people play as guests and never against each other), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (the arena's workers are spawned processes and the bots are seeded policies), [ADR-013](ADR-013-numpy-td-training.md) (the TD network that tops the ladder, and the file format conventions this report follows)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-59/spec.md`, `.knowledge/artifacts/tickets/BG-59/plan.md`, `.knowledge/artifacts/tickets/BG-57/spec.md` (the round-robin and its match log that the ratings read), `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Decision 11)

## Context

The platform's built-in bots form a ladder, from Random to the TD-Gammon network at several plies, and the product shows where each stands: the bot catalogue (BG-63) and the leaderboard (BG-71) show a rating for each, beside its points per game against PubEval. Since the scope change of 2026-12-24 (ADR-010) people play as guests and never against each other, so there are no player ratings: only bots are rated.

A rating needs a definition that fits backgammon. A backgammon match is played to n points, so a result carries more information in a long match than in a short one, and the favourite wins more often the longer it is. The bots' results come from the arena, which plays seeded matches to n points with the doubling cube and the Crawford rule, in a round-robin whose schedule depends on the seed alone (BG-57). The decisions are what the formula is, how a bot with no history is treated, in what order results are applied, where and when the ratings are computed, and how they reach the server.

## Decision

1. **The formula is FIBS's** (the First Internet Backgammon Server's). For a match to `N` points won by a bot rated `D` points above (or below, for a negative `D`) its opponent, before the match:
   - the chance the winner had of winning is `P = 1 / (1 + 10 ** (-D * sqrt(N) / 2000))`;
   - the points at stake are `4 * sqrt(N)`;
   - the winner gains `stake * (1 - P) * f` and the loser loses `stake * (1 - P) * f'`, where `f` and `f'` are the two bots' factors (decision 3). An upset moves the ratings more than an expected win does.
2. **Every bot starts at 1500**, as on FIBS. Ratings are relative: only differences mean something. Only matches to `n` points are rated; money games, people and outside bots are not (the code has no way to add them: a rated name is a bot of the arena's registry that played a log's matches).
3. **The newcomer factor is FIBS's ramp, counted in match points.** FIBS ramps a newcomer's rating changes until it has 400 experience points, the total length of the matches it has been rated on. A bot has no history on a server, so it starts with none and counts the same way: its experience is the total length of the matches it has been rated on, the factor is 5 at no experience and falls in a straight line to 1 at 400 points, and it stays at 1 beyond. A bot's experience is part of its entry in the report, so a later run continues the ramp.
4. **Results are applied one after the other, in the order the arena played them.** A rating run reads a round-robin's match log (BG-57), whose matches carry their place `order` in the schedule (round by round, the pairs shuffled by the seed), and updates the two ratings after each match. Sequential updates depend on the order, so the order is part of the result: the same log in the same order always gives the same ratings, and nothing may reorder it.
5. **Ratings are computed offline, by a command, and committed.** `backgammon-arena ratings LOG` rates the log and, with `--out`, writes a versioned JSON report (format `backgammon-bot-ratings`, version 1) that holds each bot's rating, matches, wins, games and experience, its points per game against PubEval over a number of duplicate-dice money games with the 95% interval, and its history: one entry for each run it took part in, with the run's date, seed, matches and change. A new run continues from the ratings the file holds and appends to the history; a match log is rated once (the report keeps its SHA-256). The first report is committed beside the champion, `backend/ai/src/backgammon_ai/models/ratings.json`, and the server reads it as a file; the reader validates it strictly and refuses another version.
6. **The package is pure.** `backgammon_ai.ratings` holds the formula, the update, the report model, its reader and its writer, with no numpy, no I/O and no clock; the arena's `ratings` command is the adapter that reads the match log, measures PubEval and writes the file.

## Rationale

- **The formula is the one backgammon players know.** FIBS's ratings are the convention of backgammon servers, and the formula accounts for the match length, which Elo cannot: the same two bots are further apart in a 9-point match than in a 1-point one. A bot's rating can be read like a player's.
- **The ramp is FIBS's own device, with no free constants to tune.** A larger constant factor moves the ratings further but shakes them more: on one seed's 1,500 matches, shuffling the order of the same matches moved each rating by a standard deviation of 16 to 23 points with the ramp or a constant 1, and of 63 to 81 with a constant 5 (the numbers are in the ratings page). Once its 400 points are spent the ramp is a constant 1, which FIBS settled on for experienced players; before that it moves fast, as a newcomer should, which matters for a bot that joins in a later run. The constants are FIBS's, not a fit to our data.
- **Offline, seeded and committed is reproducible, and costs nothing at run time.** A round-robin of the ladder takes tens of minutes of four processors, mostly in the search bots. A live round-robin on the server would need a paced runner, a table of ratings and changes, unseeded dice, and an operator watching a long job; it could not repeat, and it would put CPU-bound bots beside the guests' games. A committed file reads like the champion does, can be reviewed in a pull request, and gives the leaderboard the same numbers on every machine.
- **The log is the interface.** The round-robin already writes every match, with its place in the schedule, as a versioned document (BG-57), so rating is a pure function of a file, can be redone with another formula or another factor without playing a match again, and is tested without the arena.
- **Alternatives considered:**
  - *Elo*: the same idea without the match length; two bots would have one rating whatever the length played, and the platform's matches vary from 1 to 25 points.
  - *Glicko-2*: more machinery (a deviation and a volatility per bot, rating periods) for a ladder of a handful of bots that play thousands of matches, and still not aware of the match length. Its deviation is what the report's intervals and the history give us in a simpler way.
  - *A batch fit* (the maximum-likelihood ratings of the FIBS formula over all the matches, so that the order would not matter): attractive, and it would remove the order dependence, but a bot that never loses or never wins, such as Random, has no finite maximum-likelihood rating, and it is not what a server does. The sequential update keeps FIBS's meaning, and the history keeps the changes.
  - *A live server round-robin*: see above.
  - *A rating for outside bots, people or money games*: out of scope since ADR-010; the format does not stop outside bots from joining later by playing ladder bots over the Bot API, and nothing in M4 or M5 needs it.

## Consequences

### Positive

- The ratings reproduce: the same seed gives the same log, and the same log in the same order gives the same file, whatever the number of workers.
- The leaderboard and the catalogue (BG-63, BG-71) read a file; a missing or unreadable one leaves the ratings out and nothing else.
- The history keeps every run's change, so ratings are kept with the changes that made them.
- A new rung joins by a later run, which continues from the ratings already in the file.

### Negative

- Sequential updates make the result depend on the order: the same matches in another order give ratings that differ by about a dozen points (the report says the order is part of the result).
- A bot that never wins has no equilibrium rating: Random's rating is where its run left it, and a longer run lowers it further. Its points per game against PubEval is the better statement of how weak it is.
- Ratings move more slowly than the ladder's gaps once the ramp is spent, so they approach their level from the middle: a longer run gives wider gaps, and ratings from runs of different lengths are not comparable. The report records each run's size.
- A report is regenerated by an owner's command that takes minutes to an hour of four processors, not by `make check`; the tests rate a small seeded run and compare it with a golden file.

### Neutral

- Ratings are kept to two decimals, and the points per game to three, so a report that is read and written again is the same bytes; two platforms whose maths libraries differ in the last digit give the same file unless a rating falls on a rounding edge.
- The mean rating stays near 1500 but does not stay exactly there: a match between bots whose factors differ is not zero-sum.

## Related Guidelines

**Guidelines (Y###, PY###) - what to follow:**

- **PY302-PURE-FUNCTIONS**: the formula and the update depend only on their arguments and the order of the matches.
- **PY301-FROZEN-DATACLASSES**: ratings, results, changes and the report are frozen, slotted values.
- **PY105-NEWTYPE**: a bot's name is a plain string in the ratings, which know no registry; the arena's registry gives the names their meaning.
- **PY507-CUSTOM-EXCEPTIONS**: one error for a document or a match that is not valid, one for a run rated twice.
- **Y414-PROPERTY-TESTING**: two bots with one factor trade rating points one for one, for any results.

## References

- The FIBS ratings explanation at `bkgm.com/faq/Ratings.html`: the starting rating of 1500, the stake of `4 * sqrt(N)` points, and the ramp of the first 400 experience points.
- Technical Decision 11 of the blueprint, and BG-59's spec, plan and ratings page `.knowledge/03-ai/15-ratings.md`.
