# Spec: Built-in bot catalogue: the ladder as server seats, with ratings

**File:** `.knowledge/artifacts/tickets/BG-63/spec.md`
**Task ID:** BG-63
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-63-bot-catalogue`, uncommitted; Q004, Q007, Q008
and Q010 are worth the owner's confirmation)

---

## Overview

- **Summary.** The server seats the whole ladder, not only Random (FR-302, FR-314), and
  says who is on it:
  - a catalogue port lists the built-in bots in order of strength, each with its rating
    when BG-59's report has one;
  - `GET /api/v1/bots` serves it;
  - `POST /api/v1/matches` and the Bot API's `POST /api/v1/bot/matches` take a catalogue
    bot id as the opponent.
- **Problem.** `main.py` seeds one bot, `bot-random`, and the match-creation route maps the
  literal `random` to it. A guest cannot meet Heuristic, PubEval, the search bot or the TD
  bots, which BG-47 to BG-58 built and measured, and nothing tells a client which bots
  exist. BG-65 (Claude), BG-67 (the live arena) and BG-68 (the bot picker) all start from
  a catalogue.
- **Goals.** The ladder as seats in the shared process pool, with the measured depths and
  budgets; a catalogue that BG-65 extends with data and no new code path; seating that
  never assumes one side is a person; the contract and the docs.

## Success Criteria

- **S001-CATALOGUE**: `GET /api/v1/bots` lists `random`, `heuristic`, `pubeval`,
  `heuristic-1ply`, `td-0ply`, `td-1ply` and `td-2ply` (ids `bot-...`), weakest first,
  each with name, summary, rung, availability and its rating or none, and the run the
  ratings rest on (AC 1, 3).
- **S002-SEATS**: every bot plays through a `PolicyAgent` in the shared pool with the 5 s
  deadline and the heuristic fallback; the TD seats load the network once per pool worker
  at the worker's start (AC 2, 6).
- **S003-START**: a guest starts a match against any available catalogue bot; an unknown
  id, an unavailable bot and too many matches in progress are refused with typed codes;
  `random` still works (AC 4).
- **S004-BOT-API**: an outside bot starts a match against any catalogue id (AC 5).
- **S005-WHOLE-MATCHES**: every rung plays a whole seeded match to its end and always
  returns a legal play; a pool test shows no fallback on fixed positions for each rung
  (AC 7).
- **S006-CONTRACT**: `contracts/openapi.json` and the TypeScript client are regenerated
  by `make gen-types`; `protocol_version` stays 2; the fixtures come from their generator
  (AC 8).
- **S007-VALIDATED**: `make check` (PostgreSQL tests skip without Docker), `make docs`,
  `pre-commit` on the changed files; server and protocol coverage stay at 100%.

## Requirements Analysis

**Functional Requirements**

- **F001-LADDER**: the ladder's data in `infrastructure/catalogue.py`: seven `CatalogueEntry`
  values (id, display name, summary, the ratings report's key for it, a seat factory and
  an availability check), in their fixed order (Q001, Q003).
- **F002-PORT**: `application/catalogue.py`: `CatalogueBot`, `BotRating`, `SeatOptions`, the
  `Catalogue` port (`bots()`, `find(bot_id)`, both async) and the use case
  `ListBotCatalogue`; the wire body of the list is `BotCatalogue`.
- **F003-ADAPTER**: `BuiltInCatalogue` implements the port over the entries, the ratings
  and each entry's availability; `ratings.py` reads the report with BG-59's
  `read_report` (Q005, Q006).
- **F004-SEATING**: `seat_of(catalogue, bot_id)` (the one function that turns a bot id into
  an available catalogue bot or a refusal), used by `StartMatch` and `StartBotMatch`; both
  stop taking a bare id or a set of ids (Q009).
- **F005-GUEST-LIMIT**: `StartMatch` refuses a guest's sixth match against a bot in
  progress (Q008).
- **F006-WIRE**: `backgammon_protocol.catalogue`: `BotRating`, `CatalogueBot`, `BotCatalogue`;
  `Opponent` is an identifier (`hot_seat`, the legacy `random`, or a bot id); the error code
  `BOT_UNAVAILABLE` (Q007).
- **F007-ROUTE**: `GET /api/v1/bots` in `api/catalogue.py` (the Bot API's router keeps
  `api/bots.py`); `POST /api/v1/matches` maps the opponent.
- **F008-POOL**: `PolicyPool(initializer=...)` runs a function once in each worker as it
  starts; `ChampionPolicy` and `warm_champion` in `backgammon_ai.td` (Q004).
- **F009-WIRING**: `main.py` seeds the ladder's users, builds the agents from the entries,
  reads `BG_BOT_DEADLINE`, `BG_BOT_BUDGET` and `BG_POOL_WORKERS` (Q003, Q010).

**Non-Functional Requirements**

- **N001-LAYERING**: the application sees no framework, protocol model or `backgammon_ai`
  type beyond `Agent`, which it already imports; `backgammon_ai.td`, the policies and the
  pool are imported by `infrastructure/` and `main.py` only (import-linter).
- **N002-NO-MIGRATION**: no database change: the bots are `users` rows; the ratings are a
  file; a ladder bot has no per-match option to store (Q011).
- **N003-NO-PACKAGE**: nothing is added to `pyproject.toml` or `uv.lock`.
- **N004-COVERAGE**: the server and protocol packages stay at 100% line and branch
  coverage; the AI package keeps its bar.
- **N005-NO-DOCKER**: nothing here needs Docker; the PostgreSQL contract tests skip as
  they do on any machine without it.

**Edge Cases**

- **E001-UNKNOWN-ID**: 422 `NOT_FOUND`, with the ids that exist in the message (Q007).
- **E002-UNAVAILABLE**: a TD bot whose champion cannot be loaded is listed with
  `available` false, logged once, and refused with 409 `BOT_UNAVAILABLE`; the server starts
  and the other bots play.
- **E003-OUTSIDE-BOT-ID**: a registered outside bot's id is not in the catalogue: refused
  as unknown. People are never matched with outside bots (ADR-010).
- **E004-NO-REPORT**, **E005-BAD-REPORT**: the list works with no ratings and no run; the
  problem is logged (Q005). A report `read_report` refuses (another version, a damaged
  file, a history that does not add up) is a bad report.
- **E006-PARTIAL-REPORT**: a bot the report does not know (today TD 2-ply) keeps its fixed
  place and has `rating` null (Q002).
- **E011-BAD-INTERVAL**: a bot's results against PubEval whose interval does not hold
  their estimate are left out of that bot's rating alone, and logged, since the wire
  refuses such an interval.
- **E007-RANDOM-ALIAS**: `random` is `bot-random`; the alias goes through the same checks.
- **E008-HOT-SEAT**: no catalogue check, no limit: hot-seat matches never count.
- **E009-ABANDONED**: a match nobody has touched for an hour is not in progress (Q008).
- **E010-WORKER-RESTART**: when the pool replaces a failed executor, the new workers load
  the network at their start too.

**Out of Scope**

- The bot picker and every pixel of UI (BG-68); Claude, its availability, difficulty and
  budget (BG-65); a match between two catalogue bots and its pacing (BG-67), which this
  ticket only keeps possible (Q009); the ratings report and its reader in `backgammon_ai`
  (BG-59); `.github/`; Docker.

## Technical Approach

- **Strategy.** Test first (Y415), inside out: the pool's initializer and the champion
  policy, the protocol bodies, the application's values and use cases, the adapter and the
  ratings reader, the routes and their mappings, the wiring, then the contract and docs.
- **Reuse (Z113).** The agents are BG-32's `PolicyAgent`; the match start is the one
  `record_new_match` that `StartBotMatch` and the operator's `SetUpBotMatch` share; the TD
  seats are `td_policy`'s search over the champion `champion_evaluator` loads.
- **Data, not code paths.** A catalogue entry is a value; BG-65 adds entries (one per
  Claude model) to the tuple the composition root passes to `BuiltInCatalogue`, with its own
  availability check and seat factory.

### Related ADRs

- `ADR-002` (layers), `ADR-005` (a bot holds a seat), `ADR-006` (the contract is
  generated), `ADR-010` (guests only), `ADR-012` (policies in the pool, with a deadline and
  a fallback), `ADR-013` (the TD bots).

### Code Quality Considerations (Coding Standards IDs)

- Y101, Y103, Y104, Y231, Y406, Z304 (E001 to E010), PY102 (the port is a protocol), PY301
  (frozen values), PY500, PY507 (the refusals are the application's errors), PZ113 (the
  port's methods are all async; the seat factory is sync and is not on the port), PY614.

## Detailed Component Design

- **C001-POOL**: `PolicyPool(workers=None, *, initializer=None)` passes `initializer` to its
  executors, so the first and every replacement worker run it as they start.
- **C002-CHAMPION-POLICY**: `td/bots.py`: `ChampionPolicy(plies, *, top_k, budget)`, a
  `Policy` that keeps only its three settings and builds `td_policy(...)` once per process
  (a cache on the settings), so it pickles in a few dozen bytes and the network, loaded
  once per process by `champion_evaluator`, is never pickled or read per decision;
  `warm_champion()` loads it, and logs instead of raising when it cannot.
- **C003-PROTOCOL**: `catalogue.py` (F006).
- **C004-APPLICATION**: `catalogue.py` (F002, F004) and `BotUnavailableError`; `StartMatch` and
  `StartBotMatch` take `catalogue`.
- **C005-INFRASTRUCTURE**: `catalogue.py` (`CatalogueEntry`, `ladder_entries`, `BotTuning`,
  `BuiltInCatalogue`, `ChampionCheck`, `users_of`) and `ratings.py` (`read_ratings`,
  `RATINGS_FILE`).
- **C006-API**: `api/catalogue.py` (the route), `views.catalogue_view`, `views.new_match`,
  the frontend's one message for the new code (`error-messages.ts`; the picker is BG-68),
  `errors.py` (`BotUnavailableError` is 409 `BOT_UNAVAILABLE`), `RestUseCases` gains
  `list_bot_catalogue`.
- **C007-WIRING**: `main.py` (F009); `Application` gains `list_bot_catalogue`, `catalogue`;
  `contracts.py` builds its app with no ratings, so the exporter reads no file and logs
  nothing.

**Public interfaces**

| Method and path | Auth | Body | Answers |
|---|---|---|---|
| `GET /api/v1/bots` | none | None | 200 `BotCatalogue` |
| `POST /api/v1/matches` | cookie | `CreateMatchRequest` (`opponent` is `hot_seat`, `random` or a bot id) | 201; 401, 403, 409 (`BOT_UNAVAILABLE`, `LIMIT_REACHED`), 422 (`NOT_FOUND`), 429 |
| `POST /api/v1/bot/matches` | Bearer | `BotMatchRequest` (a catalogue id) | 201; 409 (`BOT_UNAVAILABLE`, `LIMIT_REACHED`), 422 (`NOT_FOUND`), as before |

```json
{"bots": [
  {"id": "bot-random", "display_name": "Random",
   "summary": "Plays a random legal play. Never doubles, always takes.",
   "rung": 1, "available": true, "rating": null},
  {"id": "bot-td-1ply", "display_name": "TD 1-ply", "summary": "...",
   "rung": 6, "available": true,
   "rating": {"fibs_rating": 1612.4, "matches_played": 120,
              "points_per_game": 0.52, "points_low": 0.48, "points_high": 0.55,
              "as_of": "2026-12-26"}}
]}
```

## Data Model

- **M001-CATALOGUE-BOT**: `id`, `display_name`, `summary`, `rung` (1 is the weakest),
  `available`, `rating` (null when the report has no entry).
- **M002-RATING**: `fibs_rating`, `matches_played`, `matches_won`, and `vs_pubeval`
  (`games`, `points_per_game`, `low`, `high`; null for PubEval itself, the yardstick).
- **M003-RATINGS-RUN**: `as_of`, `match_length`, `matches`, `matches_per_pair`, `cube`:
  the last run of the report, once for the whole list.
- No database change.

## Testing Strategy

- **U001-POOL** (`backend/ai`): the initializer runs once in each worker, again in the
  workers of a replacement executor; `ChampionPolicy` decides as `td_policy`, pickles
  small, loads once per process; `warm_champion` logs and does not raise on a bad model.
- **U002-PROTOCOL**: the bodies read and write hand-written JSON, refuse extra fields;
  `Opponent` accepts ids and refuses bad ones; the new code; schema roots; fixtures.
- **U003-CATALOGUE**: the fixed order, which ratings do not change; the ratings join and the
  run; availability, `find`; `seat_of`'s three outcomes; and a guard that the committed
  report agrees with the fixed order but for the level pair.
- **U004-RATINGS**: the committed report read into the application's values, a missing
  file, a damaged one, another version, a report with no run, an interval that misses its
  estimate.
- **U005-START**: `StartMatch` and `StartBotMatch` against the catalogue (ids, refusals, the
  limit, the window, hot-seat unaffected), on both stores through the harness.
- **I001-REST**: `GET /bots` (no cookie; with and without ratings); `POST /matches` with a
  bot id, `random`, an unknown id, an unavailable bot, the limit; the Bot API's start with
  each id.
- **I002-WHOLE-MATCHES** (`test_ladder_matches.py`): each rung plays a seeded whole match to
  its end against Random, in-process through a one-worker pool with short budgets, and
  every decision is legal; the TD seats' seeded dice keep it short.
- **I003-POOL-NO-FALLBACK**: each rung's seat decides a fixed set of positions through a
  real one-worker pool with the 5 s deadline, with no warning from the agent.
- **I004-WIRING**: `build_application` seeds the seven users idempotently, builds one agent
  per catalogue bot, and honours the new settings.

## Risk Assessment

- **R001-POOL-LOAD**: more seats on one pool. A TD 2-ply decision holds a worker for up to
  the budget (4 s). Mitigation: the pool is sized from the machine's cores (Q010), the
  fallback bounds a stuck decision at the deadline, and BG-67 must give its arena matches a
  pool of their own so that they never starve a guest's.
- **R002-RATINGS-DRIFT**: a later report could disagree with the fixed order. Mitigation: the
  guard test of U003 (Q002); and the reader is BG-59's own, so a format change is its error.
- **R003-LINUX-BLAS**: the TD workers' matrix products may use several threads on Linux
  (BG-56 R002, not measured there); one worker per core could oversubscribe. Impact low
  at the sizes in play; to be measured with the deployment.

## Open Questions

Every question is decided for this ticket; BG-65 and BG-68 can rely on the answers.

### Q001-LADDER-AND-IDS
**Decision:** seven bots, ids `bot-` plus the arena's name: `bot-random` (Random),
`bot-heuristic` (Heuristic), `bot-pubeval` (PubEval), `bot-heuristic-1ply` (Heuristic
1-ply), `bot-td-0ply`, `bot-td-1ply`, `bot-td-2ply` (TD 0-ply, 1-ply, 2-ply). The report's
key for a bot is the arena's name (`random`, ..., `td-2ply`). `heuristic-0ply` and
`heuristic-2ply` are not seats: the first is level with PubEval, and the second takes
about 35 s a game against it.
**Rationale:** the ticket says "the heuristic search bot", one; 1 ply is the measured rung
(+0.19) and fast. `bot-random` is already stored in every database.

### Q002-ORDER
**Decision:** weakest first, as the ladder page lists them, and `rung` is the position
(1 to 7). The order is the fixed one above: **ratings are shown, not sorted by.**
**Rationale:** the ticket's note says the order comes from the report when it has the bot.
BG-59's committed report (seed 1, 100 matches a pair) agrees with the measured ladder for
every bot it rates but two: Heuristic (1459) and PubEval (1382), which the ladder calls
level and whose order BG-59's own check finds swapping between seeds. The owner's note asks
to keep the ladder's order for that pair, and a rule that reorders by rating everywhere else
would be a rule that never fires today, with a tolerance to invent for the pair. So the fixed
order stands, a bot with no rating (TD 2-ply, today) keeps its place, and a test fails when
a new report disagrees with the order anywhere but the level pair, so that a person decides.
**Impact:** BG-68 shows the rating beside each bot in the order the server gives.

### Q003-SEATS
**Decision:** Random, Heuristic and PubEval play their policies; Heuristic 1-ply plays
`SearchPolicy(HeuristicEvaluator(), plies=1)`; TD 0-ply and 1-ply play the champion at 0
and 1 ply, no budget; TD 2-ply plays 2 plies, top 4, with a budget of 4 s (BG-56 Q005),
`BG_BOT_BUDGET`. All decide in the pool with the deadline `BG_BOT_DEADLINE` (5 s) and
the heuristic fallback; a forced decision and an answer to a resignation never leave the
process (BG-32).

### Q004-NETWORK-PER-WORKER
**Question:** the ticket asks that a TD seat load the network once per worker at the
worker's start, never per decision; BG-56 Q003 measured that pickling the network with the
policy costs 24 microseconds a decision and kept it, and said a worker that kept the
network "is a policy that is no longer a value".
**Decision:** the ticket wins, and the policy stays a value: `ChampionPolicy` is its three
settings, with no network, and finds the champion through the process's cache; the pool's
workers load it at start through an initializer. A decision then pickles a few dozen bytes
instead of 130 KB and reads no file.
**Rationale:** the saving is small (9% of a 0-ply round trip) but the seat is simpler to
reason about, and the first decision after a worker starts no longer pays for the load in
its deadline. The initializer never raises: a champion that cannot be loaded makes the
decision fail, and the agent falls back; in practice the catalogue has marked those bots
unavailable before any worker exists.
**Impact:** BG-56's Q003 and ADR-013's note are answered the other way for the server only:
the arena keeps `td_policy`.

### Q005-RATINGS
**Decision:** the report is read once, at start-up, from `RATINGS_FILE`
(`backend/ai/src/backgammon_ai/models/ratings.json`) with `backgammon_ai.ratings.read_report`,
which BG-59 merged. A report that is missing, unreadable or refused by the reader
(`InvalidRatingsError`: another version, a damaged file) leaves every rating out and is
logged once; the list then has no run. A bot's rating is its FIBS rating, its matches
and wins and its results against PubEval with the 95% interval (null for PubEval itself and
for a bot never measured against it). The list carries the run's size once, as
`ratings_run`, from the report's last run: its date, the matches' length in points, the
matches rated, the matches of each pair and whether the cube was on (`max_cube` above 1).
The date is therefore the run's, not repeated on each bot (the ticket's wording had it
beside each rating; one place is enough and cannot disagree).
**Rationale:** the ratings are relative (every bot starts at 1500) and bots-only, from
5-point matches with the cube; a page that shows a number must say what it rests on.

### Q006-AVAILABILITY
**Decision:** an entry's availability is an async check. The ladder's policy bots are
always available; a TD bot is available when the champion loads, checked once at
start-up and logged when not. Ladder bots are always listed, available or not, so a
picker can show them disabled; BG-65 lists Claude only while it is available.

### Q007-WIRE-AND-ERRORS
**Decision:** `Opponent` becomes an identifier: `hot_seat` is hot-seat, `random` stays as
an alias of `bot-random` for the generated client, and anything else is a bot id. The TypeScript
type widens from a union of two literals to `string`, so the current frontend still compiles
and `random` still works. A new error code, `BOT_UNAVAILABLE`, is a 409. An unknown id stays
422 `NOT_FOUND` (BG-23 and BG-50 documented it, and a body that names a missing thing is a
422; the ticket's 404 is not used). Too many matches in progress is 409 `LIMIT_REACHED`, as
for a bot. `protocol_version` stays 2: the code is sent only by REST routes, never on a
socket, and nothing on a socket changes.
**Impact:** BG-68 maps `BOT_UNAVAILABLE` to "this bot is no longer available" and fetches the
list again.

### Q008-GUEST-LIMIT
**Decision:** a guest has at most 5 matches against bots in progress, where in progress means
unfinished and written within the last hour, found in the newest 50 matches of its
history; hot-seat matches never count. The sixth start is 409 `LIMIT_REACHED`. Starts are
serialised in the process, as `StartBotMatch`'s are.
**Rationale:** the limit bounds what one guest can make the pool do, and a guest who closes
the tab leaves a match nothing ever ends; counting that match forever would lock the guest
out, so a match untouched for an hour is abandoned, not in progress.

### Q009-SEATING-HAS-NO-PERSON
**Decision (owner's note):** `seat_of(catalogue, bot_id)` is the only way a use case turns an id
into a seat's bot, and it knows nothing of who sits opposite. `record_new_match` takes two
`Player` values. A match between two catalogue bots (BG-67) is therefore a use case that
calls `seat_of` twice and `record_new_match` once, with no change here. A guest's match and
an outside bot's match differ only in who the other `Player` is.

### Q010-SETTINGS-AND-POOL
**Decision:** three settings, defaults from the benchmarks: `BG_BOT_DEADLINE` (5 s),
`BG_BOT_BUDGET` (4 s, which must be under the deadline) and `BG_POOL_WORKERS` (the
processors this process may use, which is the pool's own default). Recorded: one worker per
core, so that a 2-ply TD decision, which holds a worker for up to the budget, leaves the
other cores to the rest; a one-core host should set `BG_POOL_WORKERS=2` so that a quick
bot is never queued behind a slow one.

### Q011-SEAT-OPTIONS
**Decision (owner's note):** the seat factory is `(pool, tuning, options) -> Agent`, with
`SeatOptions(difficulty)`; the ladder ignores the options. The sessions still hold one agent
per bot user, built with the default options, because no ladder bot has a per-match choice.
BG-65 needs one for Claude's difficulty and must then decide where the choice lives (a
column on the match row, or a field of `MatchCreated`) and have `MatchSessions` ask the
catalogue's factory for the seat of each match, instead of a fixed map. Nothing else in
the seating changes.

### Q012-CATALOGUE-IS-PUBLIC
**Decision:** `GET /api/v1/bots` needs no cookie and answers only 200: it holds nothing
private, and the page that shows it may load before its guest has a session. It is read
from memory.
