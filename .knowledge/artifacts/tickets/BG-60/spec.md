# Spec: Bot API match reads and matches the operator sets up

**File:** `.knowledge/artifacts/tickets/BG-60/spec.md`
**Task ID:** BG-60
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-60-bot-match-reads`, uncommitted; Q001, Q003 and
Q006 are worth the owner's confirmation)

---

## Overview

- **Summary.** An outside bot finds and reads its matches without a lobby (FR-310, US-25),
  and the operator sets up a match between two bots from the command line, so that two
  outside bots, such as Claude Code and an SDK bot, can play each other (FR-205, UF-09):
  - `GET /api/v1/bot/matches`: the bot's own matches, in progress and finished, newest
    first, page by page;
  - `GET /api/v1/bot/matches/{match_id}/detail`: one of them, with the decision the bot owes
    and the result;
  - `backgammon-bots match WHITE BLACK`: the operator's command (ADR-010, BG-49 Q008).
- **Problem.** BG-50 lets a bot play a match it knows the id of: its `decisions` poll lists
  what it owes, and `GET /bot/matches/{id}` returns the match view. It cannot list its
  matches (a model that lost its context cannot resume), cannot read one match's decision,
  side and result in a call, and nothing sets up a match between two outside bots: people
  are never matched with bots, so only the operator can say which bots meet.
- **Goals.** The smallest read side that BG-61's tools need; no lobby, no challenge, no
  pairing; no route that sets up a match between outside bots.

## What BG-50's final shape has, and what it lacks (Q001)

| Need of the ticket | BG-50 has | BG-60 adds |
|---|---|---|
| List the bot's matches | Nothing: `decisions` lists what is owed, and only in matches in progress | `GET /bot/matches` |
| Read one match: the view | `GET /bot/matches/{id}` answers `MatchSnapshot` | kept as it is |
| Read one match: the decision owed, the bot's side, the result | Nothing in one call | `GET /bot/matches/{id}/detail` |
| Start a match against a built-in bot | `POST /bot/matches` | kept as it is |
| Set up a match between outside bots, or one outside bot and a built-in bot | Nothing | `backgammon-bots match` |

## Success Criteria

- **S001-LIST**: a bot lists its own matches, newest first, `limit` (default 20, at most
  100) and a `cursor` as BG-44's history does; each line has the id, the bot's side, the
  opponent (a built-in bot or another outside bot), the format, the score, the status,
  whether the bot owes a decision, the winner and the result from the bot's side (AC 1).
- **S002-DETAIL**: a bot reads one of its matches: the line above, the match view with its
  `seq`, and the pending `BotDecision` if the bot owes one; the result when it is over;
  another's match, a guest's and a missing one are all 404 `NOT_FOUND` with one message
  (AC 2).
- **S003-OPERATOR**: `backgammon-bots match WHITE BLACK [--length N | --money | --jacoby]`
  sets up a match between two bots, an outside bot and a built-in bot, or two outside bots;
  it works on `BG_DATABASE_URL`, refuses without it, prints the match id and what each bot's
  operator runs, and refuses an unknown or retired bot (AC 3, AC 6).
- **S004-NO-ROUTE**: the operator's use case is wired into the command line only; a test
  shows that no route and no `Application` field reaches it (AC 4).
- **S005-BEARER-AND-LIMITS**: both reads take only a Bearer token, ignore cookies and count
  against the token's rate; they are in the generated contract; `protocol_version` stays 2
  (AC 5).
- **S006-VALIDATED**: `make check` (drift included), `make docs`, `pre-commit` on the changed
  files; 100% line and branch coverage; the reads on both stores; a manual match between
  two bots over PostgreSQL, played to the end over REST.

## Requirements Analysis

**Functional Requirements**

- **F001-PROTOCOL**: `backgammon_protocol.bot_matches`: `BotMatchSummary` (a list line),
  `BotMatches` (a page: `matches`, `next_cursor`) and `BotMatchDetail` (a summary, plus
  `seq`, `state` and `decision`); schema roots `BotMatches` and `BotMatchDetail`;
  fixtures.
- **F002-LIST-USE-CASE**: `ListBotMatches.execute(principal, limit=, after=)` returns a
  `BotMatchPage`: BG-44's `history` read model, one `BotMatchLine` per match; a match in
  progress asks its session what the bot owes (Q004).
- **F003-DETAIL-USE-CASE**: `GetBotMatch.execute(principal, match_id)` returns a
  `BotMatchDetail`: the match as it stands (`load_match`), its line, and the decision the
  bot owes; a match the bot holds no seat in is `MatchNotFoundError` (Q003).
- **F004-OPERATOR-USE-CASE**: `SetUpBotMatch.execute(white, black, settings)`: no
  principal (the operator is whoever runs the server); both are users of kind bot, not the
  same bot, not two built-in bots, and no outside bot whose tokens are all revoked; it
  records the match, between games, as `StartBotMatch` does (`record_new_match`), and
  answers the match, its players and the outside bots that hold no token yet (Q005).
- **F005-ROUTES**: the two GET routes in `api/bots.py`, behind the Bot API's Bearer
  dependency, which counts the call; `BotUseCases` gains `list_bot_matches` and
  `get_bot_match`.
- **F006-COMMAND**: `backgammon-bots match` in `bots_cli.py`; `build_operator` wires
  `SetUpBotMatch` into `Operator`; `build_application` wires the two reads into
  `Application`.

**Non-Functional Requirements**

- **N001-LAYERING**: the use cases are one class each, check the principal inside, and
  import no framework or protocol model; `api/` maps with `views.py`; the import contracts
  are unchanged.
- **N002-PAGING**: keyset pages through BG-44's cursor; a match started between two calls
  shifts nothing.
- **N003-NO-MIGRATION**: no database change: `history` and `unfinished` answer both reads.
- **N004-COVERAGE**: the server and protocol packages stay at 100% line and branch coverage.
- **N005-NO-PACKAGE**: nothing is added to `pyproject.toml` or `uv.lock`.

**Edge Cases**

- **E001-NO-TOKEN**, **E002-COOKIE-ONLY**: 401 on both routes, as BG-50's.
- **E003-STRANGER**: a bot reads another bot's match, or a guest's: 404, as for a match that
  does not exist.
- **E004-CURSOR**: a cursor this API did not write, or a `limit` out of range: 422.
- **E005-EMPTY**: a bot with no match lists an empty page with a null cursor.
- **E006-BROKEN-MATCH**: a match whose session cannot be built is logged, listed as owing
  nothing; the other lines still come.
- **E007-SAME-BOT**, **E008-TWO-BUILT-IN**, **E009-UNKNOWN**, **E010-RETIRED**: the
  operator's command refuses each with its own message; nothing is stored.
- **E011-NO-TOKEN-YET**: an outside bot without a token is allowed, and the command says so.
- **E012-NO-DATABASE**: without `BG_DATABASE_URL` the command refuses, as the others do.

**Out of Scope**

- Challenges, a waiting list, pairing (the MCP server has no such tools, BG-62); a per-match
  `wait` on the poll; events on the bot socket; the SDK's methods for these reads (BG-61
  adds them; `sdk/` is not touched here).

## Technical Approach

- **Strategy.** Test-first (Y415), inside out: the protocol bodies, the application's
  values and use cases, the routes and mappings, the wiring and the command, then the
  contract and the docs.
- **Reuse (Z113).** The list is BG-44's read model and cursor, with the same page loop
  (`summaries.py`, shared with `ListMyMatches`); the operator's start shares
  `record_new_match` with `StartMatch` and `StartBotMatch`.

### Related ADRs

- `ADR-010 - Guest-only identity` (the operator's commands are on the command line; a bot
  reads only its own matches), `ADR-005` (the bot holds a client seat), `ADR-002`
  (layers), `ADR-006` (the contract is generated), `ADR-004` and `ADR-009` (the read model).

### Code Quality Considerations (Coding Standards IDs)

- Y101, Y102, Y233 (the read model), Y406, Z304 (E001 to E012), PY500, PY507 (the
  operator's refusals are the application's errors), PY102, PZ113, Z113.

## Detailed Component Design

- **C001-PROTOCOL**: `bot_matches.py` (F001), exported by `backgammon_protocol`.
- **C002-ERRORS**: `BotRetiredError` and `InvalidBotMatchError`, `ApplicationError`s the
  command prints.
- **C003-SUMMARIES**: `application/summaries.py`: `summarise(uow, entries, user_id)`,
  the page loop of `ListMyMatches`, extracted.
- **C004-VALUES**: `application/bot_matches.py`: `BotMatchLine` (a `MatchSummary` and
  `owes_decision`), `BotMatchPage`, `BotMatchDetail` (the line, the state, the version and
  the `PendingDecision`), `OperatorMatch`.
- **C005-USE-CASES**: `list_bot_matches.py`, `get_bot_match.py`, `set_up_bot_match.py`.
- **C006-VIEWS**: `api/views.py`: `bot_match_line_view`, `bot_matches_view`,
  `bot_match_detail_view`; `api/paths.py`: `bot_match_detail_path`.
- **C007-ROUTES**: `api/bots.py`.
- **C008-WIRING**: `main.py`: `Application.list_bot_matches`, `get_bot_match`;
  `Operator.set_up_bot_match`; `bots_cli.py`: `match`.

**Public interfaces**

| Method and path | Auth | Body | Answers |
|---|---|---|---|
| `GET /api/v1/bot/matches?limit=&cursor=` | Bearer | None | 200 `BotMatches`; 401, 422, 429 |
| `GET /api/v1/bot/matches/{match_id}/detail` | Bearer | None | 200 `BotMatchDetail`; 401, 404, 422, 429 |

```text
backgammon-bots match WHITE BLACK [--length N | --money | --jacoby]
```

`WHITE` and `BLACK` are bot ids, as `create` and `list` print them (the Random bot is
`bot-random`). Colours only label the sides; the opening roll decides who moves first.
`--length N` (1 to 64, default 3) plays a match to N points with the Crawford rule;
`--money` plays a money session, and `--jacoby` one with the Jacoby rule. The three are
one exclusive group, so no option contradicts another.

## Data Model

- **M001-BOT-MATCH-SUMMARY**: `match_id`, `side` (the bot's), `opponent` (`UserView`),
  `format`, `score`, `status` (`in_progress` or `finished`), `owes_decision`, `winner`,
  `result` (`won` or `lost` from the bot's side; null while played), `started_at`,
  `finished_at`.
- **M002-BOT-MATCH-DETAIL**: the summary's fields, and `seq` (the last event folded into
  `state`), `state` (the `MatchView`), `decision` (a `BotDecision`, null when the bot owes
  none, and always when the match is over).
- No database change.

## Testing Strategy

- **U001-PROTOCOL**: the bodies read and write hand-written JSON, refuse extra fields and
  inconsistent summaries (a finished match has a winner and a result; a played one neither);
  schema roots; fixtures.
- **U002-USE-CASES** (on both stores): `ListBotMatches` (empty, newest first, paging,
  finished and in progress, the result, `owes_decision`, a person refused, a broken match),
  `GetBotMatch` (own match, the decision, finished, a stranger and a missing match with one
  message), `SetUpBotMatch` (the seats, the match recorded, each refusal, no token yet).
- **U003-MAPPINGS**: the views against hand-written expectations.
- **I001-REST**: both routes through `TestClient`: auth, cookies ignored, the rate counted,
  paging and cursors, a match played to its end over REST between two outside bots set up
  by the operator's use case, a stranger refused.
- **I002-CLI**: the arguments, the output, each refusal, no database.
- **I003-NO-ROUTE**: no route and no `Application` field reaches `SetUpBotMatch`.
- **I004-WIRING**: `build_application` and `build_operator`.

## Risk Assessment

- **R001-SOCKET-DISCOVERY**: a match set up after a bot's socket said `hello` is not pushed
  to it until the bot says `hello` again; a long poll finds it within its wait, and the list
  at any time. Impact low. Mitigation: documented in the Bot API page.
- **R002-LIST-BUILDS-SESSIONS**: listing builds the sessions of the page's matches in
  progress, as a poll does for all of them. Impact low: at most 100, and the poll does it
  already.
- **R003-SDK-COMPATIBILITY**: BG-51's client reads `GET /bot/matches/{id}` as a
  `MatchSnapshot`; changing that body would break it. Mitigation: Q001.

## Open Questions

Every question is decided for this ticket; BG-61 can rely on the answers.

### Q001-NEW-ROUTE-FOR-THE-DETAIL
**Question:** The ticket proposes `GET /api/v1/bot/matches/{id}` with the decision and the
result, and BG-50 already serves that path with a `MatchSnapshot`. Which wins?

**Decision:** BG-50's route stays, and the richer read is `GET /bot/matches/{id}/detail`.
BG-51's SDK, merged beside this ticket, reads the BG-50 route strictly as a `MatchSnapshot`
(the protocol's models refuse extra fields), and `sdk/` is not this ticket's to change.
The two answer different questions: the snapshot is the event log's view; the detail is the
bot's view (side, decision owed, result).

**Rationale:** no break of a merged contract, and no second route for the same thing: the
detail holds what the snapshot lacks. A later ticket may fold the snapshot route into the
detail once BG-61 has moved the SDK.

**Impact:** BG-61 uses `detail` for `get_match_state` and `wait_for_turn`.

### Q002-LIST-LINE
**Question:** What does a list line say?

**Decision:** BG-44's `MatchSummary` fields for a seat holder, with the bot's `side`, a
non-null `opponent` (a bot never plays hot-seat, and the operator's command refuses one bot
on both sides), and `owes_decision`. `result` is `won` or `lost` from the bot's side.
Pages follow BG-44: `limit` 1 to 100 (default 20), an opaque `cursor`, `next_cursor`.

**Rationale:** one vocabulary for the guest's history and the bot's.

**Impact:** U001, I001.

### Q003-STRANGERS-GET-404
**Question:** 403 or 404 for another's match?

**Decision:** 404 `NOT_FOUND` for a match the bot holds no seat in, with the message of a
match that does not exist, so that the answer never tells which. BG-50's routes keep 403
for the commands and the snapshot (match ids are random, and the SDK may rely on it).

**Impact:** E003.

### Q004-OWES-DECISION
**Question:** Where does `owes_decision` come from?

**Decision:** From the match sessions, as BG-50's poll does: for a match in progress the
use case asks the session what the bot owes now, building the session as `hello` does. A
finished match owes nothing without asking. A match that cannot be loaded is logged and
listed as owing nothing. The decision in the detail is the session's, a `BotDecision` with
its own `state`; it is current when read, and a command that answers it later may meet
`STALE_TURN`.

**Rationale:** the sessions are the one rule for who must act (`acting_seats`); a second
copy of it would drift.

**Impact:** R002.

### Q005-OPERATOR-COMMAND
**Question:** What does `backgammon-bots match` accept and refuse?

**Decision:** Two bot ids, the first on White and the second on Black. Refused with a
message and nothing stored: an id that is no bot (`BotNotFoundError`), the same bot twice,
two built-in bots (they play each other in the arena, `backgammon-arena`), and an outside
bot that is retired: it holds tokens and all are revoked. An outside bot with no token yet
is allowed, and the output says to issue one. The format options are `--length N` (1 to
64, the wire's bound, so that every match a bot lists is one the protocol can write;
default 3), `--money` and `--jacoby`, in one exclusive group. The match is recorded between games and nothing is
published: the command is another process, and the server builds the match's session when a
bot asks, as it does after a restart. The operator's matches are not counted against a
bot's limit of 10 matches in progress, which bounds what a bot starts itself. The sweeper
leaves a match between two outside bots as it is; with a built-in bot, the first game
starts when the server next builds its session.

**Rationale:** the operator is trusted (BG-49); the refusals are the mistakes worth a clear
message.

**Impact:** U002, I002.

### Q006-OUTPUT
**Question:** What does the command print?

**Decision:** On standard output: the match id; the two bots with their sides and the format;
for each outside bot a line that says it finds the match in its list and its decisions once
it connects (and that it has no token yet, if so); for a built-in bot, that it plays inside
the server. Status 0 when set up, 1 when refused, 2 for a mistake in the arguments
(a length out of range, or two format options together).

**Impact:** I002; the operator's guide.

### Q007-NO-ROUTE
**Question:** How is "no route reaches the operator's use case" checked?

**Decision:** `SetUpBotMatch` is a field of `Operator`, not of `Application`, which is what
`create_api` receives; a test lists the OpenAPI paths and the routes (the Bot API's, the
cookie routes') and checks that the only match-creating routes are `POST /api/v1/matches`
(a guest against a bot) and `POST /api/v1/bot/matches` (a bot against a built-in bot), and
that `Application` has no field of that type.
