# Spec: The live AI arena: exhibition matches between bots, paced, with watch-only connections

**File:** `.knowledge/artifacts/tickets/BG-67/spec.md`
**Task ID:** BG-67
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-67-live-ai-arena`, uncommitted, on `main` at ce565d3;
Q001 and Q002 carry the owner's decisions of 2026-12-25)

---

## Overview

- **Summary.** Let people make the AIs play each other and watch (FR-211, FR-312, US-18,
  US-19, ADR-017):
  - a guest starts an **exhibition**: a match between any two available bots of the
    catalogue, at a chosen format and, for each Claude seat, a chosen difficulty;
  - the bots decide in an **arena pool** of their own, each decision taking at least a
    pace of 1.5 s, so a person can follow;
  - anyone with a session may **watch** it live on a watch-only socket: it receives the
    match's events and cannot send a command; a finished exhibition is an ordinary stored
    match, so the replay viewer and its win-probability chart work on it;
  - the **limits** keep the show from hurting the product, and the shared money cap of
    BG-65 keeps the paid seats from hurting the owner.
- **Problem.** BG-63 seats the whole ladder and BG-65 the Claude models, but a match needs a
  person on one side: nothing lets two bots meet in the product, and nothing lets a person
  watch a match they do not play.
- **Goals.** Claude Opus against Claude Haiku, Claude against TD-Gammon, TD against Random,
  watchable live and replayable afterwards, with no new way to spend money that the guards do
  not already bound.

## Success Criteria

- **S001-START**: `POST /api/v1/arena/matches` starts a match between two available catalogue
  bots (the same bot twice is allowed: two seats, two agents) and answers 201 with its
  `ExhibitionSummary`; the match plays by itself to its end.
- **S002-PACED**: each decision of an exhibition's seat takes at least `BG_ARENA_PACE` seconds
  (1.5 by default, 0 for tests), the pace runs beside the decision, and the decision's own
  deadline never counts it.
- **S003-WATCH**: a session without a seat connects to `/ws/matches/{id}` of an exhibition,
  says `hello`, and receives `welcome` (role `watcher`), the events it missed, the presence,
  then every event, in order; a command it sends is refused with `FORBIDDEN` and never
  applied; a match that is not an exhibition refuses it with close code 4403.
- **S004-LIMITS**: past `BG_ARENA_MATCHES` exhibitions in progress, or one per guest, or
  `BG_ARENA_PAID_MATCHES` with a paid seat, a start is refused with 409 `LIMIT_REACHED`;
  watchers are bounded per match and per client address (close code 4429).
- **S005-COST**: an exhibition with a paid seat needs the catalogue to offer that bot, so
  the kill switch and the day's budget refuse it (409 `BOT_UNAVAILABLE`) and stop a running
  one's paid calls at the next decision (BG-65), through the same `MeteredSeat` and
  `LlmGuard`.
- **S006-LIST**: `GET /api/v1/arena/matches` lists the live and the recent exhibitions,
  newest first.
- **S007-REPLAY**: anyone with a session reads an exhibition's snapshot and replay
  (`GET /matches/{id}`, `GET /matches/{id}/replay`); no other match's.
- **S008-VALIDATED**: tests with in-memory fakes and fake LLM clients only, at 100% coverage
  of the new modules; `make check` (the PostgreSQL tests skip without Docker), `make docs`,
  `pre-commit` on the changed files.

## Requirements Analysis

**Functional Requirements**

- **F001-FLAG**: a match row carries `exhibition_by`, the id of the guest who started it, or
  null. Only `StartExhibition` sets it; no request, token or command line can (Q002).
- **F002-START**: `StartExhibition` (a person with the player role; both seats are catalogue
  bots, each through BG-63's `seat_of`, so an unknown id is `BotNotFoundError`, an
  unavailable bot, a paid one while the kill switch is on or the budget is spent, is
  `BotUnavailableError`); it stores each side's difficulty as `StartMatch` does, checks the
  limits under one lock, records the match through `record_new_match`, publishes it and
  builds its session, which starts it.
- **F003-ROUTING**: `SeatOptions.exhibition` tells the seating the seat is an exhibition's;
  `ArenaSeating` gives such seats the arena's own seating (own `PolicyPool`, `PacedAgent`
  around every agent) and every other seat the guests' seating (Q004).
- **F004-PACE**: `PacedAgent` runs the agent's decision and a sleep of the pace together,
  and returns the decision when both are done; with a pace of 0 it is the agent.
- **F005-ACCESS**: `require_viewer` admits a seat's holder, or anyone when the match is an
  exhibition; `CatchUp`, `GetMatchReplay` and `GetMatchSnapshot` use it. Nothing else reads
  another's match (Q003).
- **F006-WATCH**: `GetWatching` returns the place of a watcher (no side) in an exhibition
  whose two seats are both built-in bots, or raises `NotAParticipantError`. The socket
  serves it as a `Connection` with no side: `hello` is answered with `welcome`, a catch-up
  and the presence; it owes no decision and builds no session; a command is refused.
- **F007-LIST**: `ListExhibitions` returns the newest exhibitions (limit 1 to 50, default 20)
  with their players, score, status and whether a paid model plays.
- **F008-STORE**: `MatchRepository.exhibitions(limit)`, in memory and in PostgreSQL;
  migration 0007 adds `matches.exhibition_by` and a partial index.
- **F009-SETTINGS**: `BG_ARENA_MATCHES` (2; 0 turns the arena off), `BG_ARENA_PACE` (1.5),
  `BG_ARENA_PAID_MATCHES` (1), `BG_ARENA_WORKERS` (2).

**Non-Functional Requirements**

- **N001-IMPORTS**: ADR-002's layers hold: the application knows no pool; `api` imports no
  adapter.
- **N002-NEVER-STARVE**: a guest's match never waits on the show: the arena has its own pool,
  and its own cap on concurrent matches.
- **N003-COVERAGE**: every new module at 100% line and branch coverage, except the
  PostgreSQL adapter's statements, which need Docker.
- **N004-ADDITIVE**: no existing message or body changes; `protocol_version` stays 2 (Q006).

**Edge Cases**

- **E001-RESTART**: an exhibition unfinished at a restart is resumed by the startup sweeper
  like any bot match (its seats are agent seats); a watcher reconnects with `last_seq`.
- **E002-SAME-BOT**: the same bot on both seats is a valid exhibition.
- **E003-PAID-FALLBACK**: a paid seat that falls back (switch, budget, deadline) plays the
  heuristic bot's move and the exhibition goes on (BG-65's notice).
- **E004-WATCH-FINISHED**: a watcher of a finished exhibition gets the whole log, then
  nothing more; `hello` with the last `seq` gets nothing.
- **E005-GUESSED-ID**: a match id that does not exist is 4404; an existing one that is not an
  exhibition is 4403, as for any non-participant.
- **E006-STARTER-GONE**: the guest that started an exhibition may be removed once idle; the
  column has no foreign key.

**Out of Scope**

- An automatic scheduler that keeps matches running (Q001); retention of finished
  exhibitions (Q009); the arena page and the watch page (BG-71); commentary on the watcher's
  socket (BG-66's); end-to-end tests (BG-72); `.github/`; Docker runs.

## Technical Approach

- **Strategy.** Test first (Y415), inside out: the record and the store, the access rule, the
  use cases, the pace and the routing, the protocol, the sockets, the REST routes, the
  wiring, the contract, the docs.
- **One rule of access.** The match row says whether anyone may watch it; everything that
  reads a match for a non-participant asks the same `require_viewer`.

### Related ADRs

- `ADR-002` (layers), `ADR-004` (event sourcing: an exhibition is an ordinary match),
  `ADR-005` (one instance, one writer per match, the channel; spectators were out of scope
  there), `ADR-006` (generated contract), `ADR-010` (guests only), `ADR-012` (agents, the
  pool), `ADR-014` (the guards of paid models). **ADR-017** (new) decides the arena.

### Code Quality Considerations (Coding Standards IDs)

- Y103, Y104, Y221, Y225, Y235, PY102, PY301, PY500, PY507, PZ113, Y406, Z304, Z305.

## Detailed Component Design

- **C001-RECORD** (`application/matches.py`): `MatchRecord.exhibition_by: UserId | None`
  and `MatchRecord.is_exhibition`.
- **C002-ACCESS** (`application/access.py`): `require_viewer(principal, match)`.
- **C003-EXHIBITIONS** (`application/exhibitions.py`): `NewExhibition`, `Exhibition` (the
  list line), `ExhibitionPage`, `StartExhibition`, `ListExhibitions`, the limits
  (`MAX_EXHIBITIONS_PER_GUEST`, `EXHIBITION_ACTIVE_WITHIN`) and `ExhibitionLimits`.
- **C004-WATCHING** (`application/participation.py`): `GetWatching`;
  `Participation.is_watcher`.
- **C005-SEATING** (`application/catalogue.py`, `match_sessions.py`): `SeatOptions.exhibition`,
  passed from the match's row.
- **C006-ARENA** (`infrastructure/arena.py`): `PacedAgent`, `PacedSeating`, `ArenaSeating`.
- **C007-STORES**: `InMemoryMatchRepository.exhibitions`, `PostgresMatchRepository.exhibitions`,
  `tables.matches.exhibition_by`, `rows.py`, migration `0007_exhibitions.py`.
- **C008-PROTOCOL** (`backgammon_protocol/arena.py`): `StartExhibitionRequest`,
  `ExhibitionSummary`, `Exhibitions`, `WelcomeMessage`, `WatcherMessage`.
- **C009-API**: `api/arena.py` (routes), `api/connection.py` (`Connection` with a watcher
  role, `CloseCode` reasons), `api/channels.py` (the watcher admission and its limits),
  `api/views.py` (`exhibition_view`, `welcome_message`), `api/errors.py` (documented
  refusals).
- **C010-WIRING** (`main.py`): the arena pool, the seating, the use cases, the settings;
  `Application` gains `start_exhibition`, `list_exhibitions`, `get_watching`,
  `exhibition_starts` and the arena pool.

**Public interfaces**

| Change | Where |
|---|---|
| `POST /api/v1/arena/matches`: `StartExhibitionRequest` to `ExhibitionSummary` (201, `Location` the match) | REST |
| `GET /api/v1/arena/matches?limit=`: `Exhibitions` | REST |
| `/ws/matches/{id}` accepts a watcher of an exhibition: `welcome`, events, presence, `error` | WebSocket |
| `GET /matches/{id}` and `/matches/{id}/replay` readable by anyone for an exhibition | REST |
| `409 LIMIT_REACHED` (arena full, paid limit, one per guest); `429` (starts per hour) | REST |

```json
{"white": "bot-claude-opus-5-5", "black": "bot-claude-haiku-5-5",
 "format": {"type": "match", "length": 3},
 "white_difficulty": "hard", "black_difficulty": null}
```

## Data Model

- **M001-EXHIBITION-BY**: `matches.exhibition_by text null`, the starter's user id; the
  partial index `ix_matches_exhibitions (created_at, id) WHERE exhibition_by IS NOT NULL`,
  for the list and the limits. No foreign key (E006).

## Testing Strategy

- **U001-RECORD**: the column in both stores (the contract suite), `exhibitions()` order,
  limit and staged rows; migration 0007 as SQL; the codec's rows.
- **U002-ACCESS**: `require_viewer`; `CatchUp`, snapshot and replay of an exhibition by a
  stranger, and still refused for any other match.
- **U003-START**: both seats checked through `seat_of`; difficulties stored; each limit; the
  arena off; the unavailable and the unknown bot; paid detection; concurrent starts.
- **U004-PACE**: `PacedAgent` with a recording sleeper (the pace, concurrency with the
  decision, errors, pace 0); `PacedSeating`; `ArenaSeating` routing.
- **I001-WHOLE**: a whole exhibition between two policy bots (TD 0-ply against Random, in a
  real pool, pace 0), and between fake agents with a pace.
- **I002-WATCH**: a watcher receives `welcome`, every event of a whole exhibition in order,
  and the presence; is refused on a command; is refused on a guest's match and on a guessed
  id; the limits; a reconnect with `last_seq`.
- **I003-REST**: start, list, the limits, the origin, the refusals; the contract.
- **I004-COST**: with a fake LLM client: the kill switch and the spent budget refuse a paid
  exhibition; a second paid one is refused; a running one falls back at the next decision.

## Risk Assessment

- **R001-SPEND**: a paid exhibition spends like a paid match; the shared cap, the kill switch,
  the deadline and one paid exhibition at a time bound it. A match of 3 points is about
  100,000 tokens a side at most (BG-65).
- **R002-CPU**: the arena pool's workers and the pace are the dials: `BG_ARENA_MATCHES=0`
  turns the arena off, `BG_ARENA_WORKERS` bounds its processes.
- **R003-WATCHER-FLOOD**: watchers are bounded per match and per address; each one's queue is
  bounded (BG-24) and a slow one is closed.

## Open Questions

Every question is decided for this ticket.

### Q001-NO-SCHEDULER
**Decision (owner, 2026-12-25):** no scheduler starts matches by itself; a person starts each
exhibition, between **any** two available catalogue bots, Claude included. The ticket's
scheduler and its "never Claude" rule gave way to the owner's wish to make Claude Opus play
Claude Haiku, or Claude play TD-Gammon, and watch. **Rationale:** the guards of BG-65 (the
shared money cap, the kill switch, difficulty, the deadline) and the paid-exhibition limit
below bound the cost that "no guest asked for" was meant to avoid. `BG_ARENA_MATCHES` is the
most exhibitions in progress at once, and 0 turns the arena off.

### Q002-FLAG-IS-THE-STARTER
**Decision:** the ticket's `watchable` flag is a nullable column `exhibition_by`, the starter's
user id: the flag, and what the per-guest limit needs, in one column. Exhibition and
watchable are the same thing; `StartExhibition` is the only writer.

### Q003-PUBLIC-READ
**Decision:** an exhibition is public to every session: watchable, and its snapshot and replay
readable. It holds no person's data: both seats are built-in bots, checked when it starts and
again when a watcher joins. A guest's own match, and a match the operator set up, stay
private to their seats (ADR-010).

### Q004-OWN-POOL-AND-ROUTING
**Decision:** `ArenaSeating` routes a seat by `SeatOptions.exhibition`, read from the match's
row, so an exhibition resumed by the sweeper is routed the same. The arena's pool has
`BG_ARENA_WORKERS` workers (2 by default; they start on first use), so a show never queues a
guest's decision. Claude seats ignore the pool; they are paced the same.

### Q005-LIMITS
**Decision:** in progress means unfinished and written in the last 10 minutes
(`EXHIBITION_ACTIVE_WITHIN`: a paced match writes every few seconds, so a silent one is dead
and must not hold a slot, as BG-63's hour does for abandoned games). Limits, checked under one
lock in this order: the arena is open (`BG_ARENA_MATCHES` above 0) and not full; the guest has
no exhibition in progress (one per guest); with a paid seat, fewer than `BG_ARENA_PAID_MATCHES`
(1) paid exhibitions in progress, server-wide. The shared cap bounds the money; this bounds
the number of paid matches playing at once. Starts also count against a limiter of 20 an hour
per guest (`exhibition_starts`). Per-guest rules: a guest makes a new session for free
(BG-52), so the per-guest limit is fairness, and the server-wide ones are the protection.

### Q006-WELCOME-AND-THE-VERSION
**Decision:** a watcher's socket speaks `WatcherMessage`: `welcome` (role `watcher`, the
players, the fixed perspective, White), then the `snapshot`, `event`, `presence` and `error`
messages of `ServerMessage`. It is a new union beside `ServerMessage`, so the union that
players' clients parse does not change, and `protocol_version` stays 2: nothing a client
receives today changes. A watcher sends `hello` and nothing else; any command is parsed and
refused with `FORBIDDEN`. A watcher never receives `decision_required`: no seat is its own.

### Q007-NO-CHOICE-OF-PACE
**Decision:** the pace is the operator's setting, not the request's: a guest cannot ask for an
arena that plays at full speed. The floor is 1.5 s per decision (a roll and a play are two
decisions, so a turn takes about 3 s); a decision that takes longer takes longer. It is
`BG_ARENA_PACE`, 0 in tests and the operator's choice to speed up.

### Q008-WATCHER-LIMITS
**Decision:** 100 watchers per match and 10 per client address, constants of `MatchChannels`
(parameters in tests); past them, close code 4429 with a reason that says so. The address is
`client_key` of the connection's address, as the guest limits use. A watcher needs a guest
session (BG-52) and an allowed Origin, as a player does.

### Q009-NO-RETENTION
**Decision:** finished exhibitions stay, as stored matches; the ticket's pruning is left out
of this ticket. The owner wants the recorded games to compare the models, the listing is
bounded by its limit, and starts are bounded by the limits above. A later ticket may prune.

### Q010-RESTART
**Decision:** an exhibition in progress at a restart is resumed by the startup sweeper (its
seats are agent seats), like any bot match, rather than deleted: the match is an ordinary
stored match, and a paid one still runs under the guards.

### Q011-EVERY-KEY-SENT
**Decision:** BG-19's rule holds: `StartExhibitionRequest` sends both difficulties always
(`null` for a bot's default or a bot without levels), and `ExhibitionSummary` writes every
key.
