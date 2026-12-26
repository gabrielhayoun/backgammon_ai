# Spec: Commentary: the wire, storage and replay frames

**File:** `.knowledge/artifacts/tickets/BG-66/spec.md`
**Task ID:** BG-66
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-66-commentary-backend`, uncommitted, on `main` at
04c028e)

---

## Overview

- **Summary.** Carry what a bot says about its play from the bot to the screen (FR-315,
  US-16, PRD OQ-09):
  - a Claude seat's one-line **comment** on each play;
  - a TD bot's **analysis** line, its own numbers in a fixed template;
  - a metered seat's **notice** that Claude is resting (BG-65's `FallbackNotice`, which
    BG-65 only logs).

  Each is stored with the event it belongs to, in the unit of work that appends the event,
  sent with that event on the match socket (to the players and to the watchers of an
  exhibition, BG-67), and returned in the replay's frames. The panel that shows it is
  BG-69's.
- **Problem.** BG-34's agent already returns a comment with each Claude play (`LlmCall`),
  and BG-65 knows when a seat falls back, but both stop at the server's log: no contract
  carries them, no table keeps them, and a replay cannot show what was said.
- **Goals.** The owner can watch Claude play and read what it says, live and in the
  replay, with no new way to spend money and no way for model text to harm a client.

## Success Criteria

- **S001-CARRIED**: a whole match whose Claude seat (a fake LLM client) comments: each
  play's comment is stored, arrives on the socket with its `event`, and is in the replay's
  frame of that event.
- **S002-RECONNECT**: a client that reconnects with `last_seq` receives the commentary of
  the events it missed, with those events; a `snapshot` catch-up carries the most recent
  commentary (at most 20).
- **S003-ONCE**: a duplicate command adds no commentary; a command refused as stale stores
  none.
- **S004-KINDS**: the three kinds work end to end: `comment` (Claude), `analysis` (a TD
  bot, in the fixed template), `notice` (the seat's fallback), the notice stored once, at
  the event where the switch took effect. Random, Heuristic, PubEval and Heuristic 1-ply
  say nothing.
- **S005-TEXT**: commentary is plain text of 1 to 200 characters with no control
  characters: the application cleans what a seat says, the store and the wire models
  refuse anything else.
- **S006-ACCESS**: commentary reaches only who may see the match: the participants of a
  guest's match, anyone for an exhibition.
- **S007-VALIDATED**: tests with in-memory fakes and fake LLM clients only, at 100%
  coverage of the new modules; `make check` (the PostgreSQL tests skip without Docker),
  `make docs`, `pre-commit` on the changed files.

## Requirements Analysis

**Functional Requirements**

- **F001-DECISION**: a `Decision` may carry a `Comment` (a kind and a text): what the seat
  says with its decision (Q002). The Claude agent fills it from its call's comment.
- **F002-COMMAND**: a `TurnCommand` may carry the same `Comment`. Only a match session sets
  it, as the bot's command; the API builds every other command, so a guest or an outside
  bot cannot say anything on a seat's behalf.
- **F003-STORE**: `HandleTurnCommand` turns the command's comment into a `Remark` (author,
  side, kind, cleaned text) and gives it to `MatchRepository.append(..., remarks=)`, which
  writes a `Commentary` row for the first event the command records (Q003), in the unit of
  work of the events. A recorded event carries its `commentary` (a tuple).
- **F004-READ**: `events()` and `command_events()` return each event with its commentary;
  `recent_commentary(match_id, limit)` returns the last ones in `seq` order.
- **F005-WIRE**: `EventMessage` and `ReplayFrame` gain `commentary` (a tuple of
  `CommentaryView`); `SnapshotMessage` gains `commentary` too, the most recent ones
  (Q007). `WelcomeMessage` is unchanged.
- **F006-TD**: an `AnalysingSeat` wraps a TD bot's agent: after a play, it asks BG-64's
  `analyse_state` for the position the play leaves and says, in the fixed template, the
  bot's chances (Q004). It never delays a decision beyond the analysis, never fails one,
  and says nothing when the network cannot answer or the play ends the game.
- **F007-NOTICE**: `MeteredSeat` and `StandbySeat` put the notice in the fallback
  decision they return, once, as they tell the notice sink (Q005).
- **F008-TEXT**: `clean_commentary` removes control and format characters, joins the
  whitespace, cuts at 200 characters with an ellipsis, and gives nothing for an empty
  text (Q006).

**Non-Functional Requirements**

- **N001-IMPORTS**: ADR-002's layers hold; the application knows no network: it asks the
  `PositionAnalyser` port. `backgammon_ai.decisions` stays free of server code.
- **N002-ADDITIVE**: no existing key, message or body changes; `protocol_version` stays 2
  (Q008).
- **N003-RULES-ONLY**: the engine's events and the match's state never depend on
  commentary: a match replays the same without it (ADR-004).
- **N004-COVERAGE**: every new module at 100% line and branch coverage, except the
  PostgreSQL adapter's new statements, which need Docker.

**Edge Cases**

- **E001-SAME-BOT**: an exhibition may seat one bot on both sides, so the author does not
  tell the side: commentary names the `side` too (Q009).
- **E002-LOST-NOTICE**: a notice rides on the seat's next command; if that command is
  overtaken (the turn passed) the notice is lost, and the seat does not repeat it. The
  seat is cancelled when the turn passes, so this needs a command that was already queued
  to be refused, which the session's ordering prevents in practice.
- **E003-TWO-EVENTS**: a command that records several events (a play that wins the game
  also records `GameWon`) attaches its commentary to the first, the play itself.
- **E004-GAME-OVER-ANALYSIS**: a play that ends the game has no position left to value:
  no analysis line.
- **E005-MODEL-FAILS**: no network, or a network that raises: the decision stands with no
  analysis, a log line says why (BG-64's analyser already logs).

**Out of Scope**

- The panel, the live region and the replay's markers (BG-69); the arena pages (BG-71);
  end-to-end tests (BG-72); "blunder" labels and any analysis after the fact (Z113);
  commentary from outside bots on the Bot API; deleting commentary; `.github/`; Docker
  runs.

## Technical Approach

- **Strategy.** Test first (Y415), inside out: the vocabulary (ai, application), the
  stores, the use case, the session, the seats, the protocol, the socket and the replay,
  the wiring, the contract, the docs.
- **Commentary is a side record.** The engine's events stay rules only; commentary lives
  in its own table, joined to an event by `(match_id, seq)`, and the application's
  `RecordedEvent` carries it only so that every reader of the log gets it with the event.

### Related ADRs

- `ADR-002` (layers), `ADR-003` (the server decides), `ADR-004` (event sourcing: the log
  is rules only), `ADR-005` (the channel), `ADR-006` (generated contract), `ADR-012`
  (agents: the `Decision` gains an optional field), `ADR-014` (paid models), `ADR-017`
  (the arena).

### Code Quality Considerations (Coding Standards IDs)

- Y233, Y235, Y102, PY500, PY301, PY107, Z108, Z304, Y406, TZ103 (text, never markup),
  Y415.

## Detailed Component Design

- **C001-COMMENT** (`backgammon_ai/decisions.py`): `CommentKind` (`comment`, `analysis`,
  `notice`), `Comment(kind, text)`, `Decision.comment: Comment | None = None`.
- **C002-LLM** (`backgammon_ai/llm/agent.py`): a standing play returns the decision with
  `Comment("comment", text)`; an empty comment adds none.
- **C003-COMMENTARY** (`application/commentary.py`): `MAX_COMMENTARY_LENGTH` (200),
  `RECENT_COMMENTARY` (20), `clean_commentary`, `Remark`, `Commentary`, `remark_of`,
  `analysis_line`, `notice_text`.
- **C004-RECORD** (`application/matches.py`): `RecordedEvent.commentary`; `MatchSnapshot`
  gains `commentary` (empty except for a catch-up's snapshot).
- **C005-PORT** (`application/ports.py`): `MatchRepository.append(..., remarks=())` and
  `recent_commentary(match_id, *, limit)`.
- **C006-USE-CASE** (`handle_turn_command.py`, `actions.py`, `seats.py`,
  `match_session.py`): `TurnCommand.comment`; the use case builds the remark; the session
  passes the decision's comment.
- **C007-READS** (`catch_up.py`): a snapshot catch-up reads `recent_commentary`; the
  events keep theirs.
- **C008-STORES**: `InMemoryMatchRepository`; `tables.match_commentary`, `rows.py`,
  `stage.py`, `repositories.py`, `unit_of_work.py`; migration `0008_commentary.py`.
- **C009-SEATS** (`infrastructure/commentary.py`, `llm.py`, `catalogue.py`, `main.py`):
  `AnalysingSeat`, `with_analysis`; the notice in `MeteredSeat` and `StandbySeat`;
  `CatalogueEntry.analysed`.
- **C010-PROTOCOL** (`backgammon_protocol/commentary.py`, `messages.py`, `history.py`,
  `mappers.py`): `CommentaryView`, the three `commentary` fields, the mappers.
- **C011-API** (`api/feed.py`, `api/views.py`): the feed sends each event's commentary and
  the snapshot's; `replay_view` maps the frames'.

**Public interfaces**

| Change | Where |
|---|---|
| `event.commentary`: `CommentaryView[]`, always written, empty when nothing was said | WebSocket |
| `snapshot.commentary`: the last 20 comments, `seq` order | WebSocket |
| `frames[].commentary` | `GET /api/v1/matches/{id}/replay` |

```json
{"type": "event", "seq": 14, "event": {"type": "play_made", "...": "..."}, "state": {"...": "..."},
 "commentary": [{"seq": 14, "author": "bot-claude-opus-5-5", "side": "black",
                 "kind": "comment", "text": "Making my five-point is worth the risk."}]}
```

## Data Model

- **M001-MATCH-COMMENTARY**: `match_commentary (match_id text, seq int, author text, side
  text, kind text, text text)`, primary key `(match_id, seq, author, kind)`, foreign key
  `(match_id, seq)` to `match_events`, checks on the side, the kind and the text's length
  (1 to 200). Rows are written after the events of the same transaction. No index beyond
  the key: reads are ranges of `(match_id, seq)`.

## Testing Strategy

- **U001-VOCABULARY**: `Comment`, `Decision`, the Claude agent's comment; `clean_commentary`
  (control characters, format characters, whitespace, length, empty), `Remark` and
  `Commentary` validation, the template, the notices' texts.
- **U002-STORES**: the repository contract suite on both stores: a command's commentary
  attached to its first event, in `events`, `command_events` and `recent_commentary`; the
  unit of work reads its own, no other sees it before the commit; a rollback drops it; one
  per `(seq, author, kind)`; the codec's rows; migration 0008 as SQL.
- **U003-USE-CASE**: `HandleTurnCommand`: stored and published with the events, once, never
  for a refusal, cleaned, none for a command without a comment.
- **U004-SEATS**: `AnalysingSeat` with a fake analyser and the real decider; the notice in
  `MeteredSeat` and `StandbySeat`; `with_analysis` for the TD entries only.
- **U005-PROTOCOL**: the models (parse and serialise, the length bound, control
  characters, the `seq` of an event's commentary), the mappers, the golden fixtures.
- **I001-WHOLE**: a whole match against a Claude bot (fake client): the socket, the store
  and the replay carry the comments; a reconnect re-sends them; a snapshot catch-up carries
  the recent ones; the budget's notice once; a TD match carries the template; a Random
  match carries none; an exhibition's watcher receives the commentary; a stranger is
  refused.

## Risk Assessment

- **R001-MODEL-TEXT**: model output is untrusted; the application cleans and bounds it
  before it is stored or sent, and the client renders it as text (BG-69). Nothing a model
  writes is parsed as markup, a path or a command.
- **R002-ANALYSIS-COST**: one network evaluation per TD play, in a worker thread, in the
  agent's own task, beside the arena's pace: a few milliseconds.
- **R003-GROWTH**: commentary is at most three rows per command and 200 characters each;
  the snapshot's tail is bounded.

## Open Questions

Every question is decided for this ticket.

### Q001-SIDE-RECORD
**Decision:** commentary is **not** a domain event: it is a side record in its own table,
joined to an event by `(match_id, seq)`. **Rationale:** it is presentation, never part of
the rules; a match must fold and replay the same without it (ADR-004), the engine's event
union stays rules only, and dropping or redacting commentary later changes no match. It is
written in the same unit of work as the event it belongs to, so it is never ahead of or
behind the log, and the version of the match is still the `seq` of the last event.

### Q002-COMMENT-ON-THE-DECISION
**Decision:** `Decision` gains an optional `comment`, a `Comment` of a kind and a text,
rather than the ticket's bare string. **Rationale:** an additive change to ADR-012's
contract (`Decision(action=..., play_id=...)` still means what it did; no policy sets it).
The text alone could not say whether a line is the model's comment, a network's analysis or
the seat's notice, and those three come from three different places (the agent, a seat
wrapper, the metered seat); one value carries all of them through the same `Agent` method,
so the session needs no side channel.

### Q003-FIRST-EVENT
**Decision:** commentary belongs to the **first event** the command records. A roll records
`DiceRolled`; a play records the play (and `GameWon` and `MatchWon` after it when it ends
the game): the comment sits on the play. **Rationale:** the frame that shows the play shows
what was said about it.

### Q004-TD-ANALYSIS
**Decision:** the network bots (TD 0-ply, 1-ply, 2-ply: `CatalogueEntry.analysed`) say, after
each play with a position left, `"{display name}: wins {win}%, gammon {gammon}%"`, for
example `TD 2-ply: wins 61%, gammon 18%`: the champion's cubeless chances for the bot's own
side in the position its play leaves (BG-64's `analyse_state`; the gammon figure counts
backgammons too). `AnalysingSeat` wraps the agent; it plays the chosen play on the request's
state with the engine's decider to get the position, so no rule is written twice. Random,
Heuristic, PubEval and Heuristic 1-ply say nothing: they have no numbers of their own, and
the panel tells a guest that the bot does not comment. **PRD OQ-09 is closed** this way: the
network bots comment with numbers, in a fixed template, never in prose; Claude comments in
prose; the others are silent. The template carries the bot's name, not the ticket's
"TD-Gammon" (the catalogue's names are "TD 0-ply" to "TD 2-ply").

### Q005-NOTICE
**Decision:** the seat's notice becomes a `Comment("notice", text)` in the fallback decision
returned at the moment the seat tells its notice sink, so it is stored once, at the event
where the switch took effect, and not again until the model has played again. The texts,
at most 200 characters, say what happened and what plays now:
`switched_off` "Claude is switched off by the operator: the heuristic bot plays for now.",
`budget_spent` "Claude is resting: the day's budget is spent. The heuristic bot plays until
it recovers.", `not_configured` "Claude cannot be called on this server: the heuristic bot
plays." The name comes from the seat (`LlmModel.display_name`). `NoticeSink` stays: the
server still logs the notice.

### Q006-PLAIN-TEXT
**Decision:** `clean_commentary` drops the characters of the Unicode categories Cc and Cf
(controls, zero-width and bidirectional-override characters) and the line and paragraph
separators, turns every run of whitespace into one space, trims, and cuts a text over 200
characters to 199 plus an ellipsis; a text that is empty after cleaning is not stored.
Angle brackets and other punctuation stay: the text is never parsed, and the client renders
it as text (TZ103). The store refuses what the cleaner would change (`Commentary` and
`Remark` raise `ValueError`), and `CommentaryView` refuses it too, by a length bound and a
pattern that excludes controls and the bidirectional and zero-width formats, so a client
need not trust the server. Nothing here is a secret: a comment never holds a key, and the
bound is what limits how much a model can say.

### Q007-WIRE
**Decision:** `commentary` is a tuple of `CommentaryView` (`seq`, `author`, `side`, `kind`,
`text`) on `EventMessage` (its items have the event's `seq`, which the model checks) and
`ReplayFrame`: a required key like every key of the protocol (BG-19, which a test of the
schema holds), so the server always writes it, `[]` when nothing was said, and the
ticket's "optional" is read as "empty for most events"; `SnapshotMessage.commentary` carries
the most recent 20 (`RECENT_COMMENTARY`) in `seq` order, so a client that jumps forward
still sees what was just said. `WatcherMessage` shares `EventMessage` and `SnapshotMessage`,
so watchers receive commentary without a new message. A client that reconnects with
`last_seq` gets the commentary of the events it missed with those events; the feed sends an
event's commentary exactly once because it sends the event once.

### Q008-PROTOCOL-VERSION
**Decision:** `protocol_version` stays **2**. **Rationale:** the change adds a key to server
messages and breaks no message a client sends or reads today: `hello` is unchanged, and the
generated client's Zod objects ignore a key they do not know, so a client built before
this ticket goes on playing. Bumping it would make the server refuse every such client
with 4426, to protect them from a key they ignore. A change that removes or renames a key,
or that a client must understand to play, would bump it. The models of this package do
require the key, so a client regenerated from the contract (the frontend's golden
fixtures, written by the generator) reads one shape.

### Q009-SIDE-AND-AUTHOR
**Decision:** commentary names its `author` (the bot's user id, as the ticket asks) and the
`side` the author played. **Rationale:** an exhibition may seat the same bot on both sides
(BG-67 E002), and then the author cannot tell which side spoke; the panel needs the side to
show a name and a colour. The key `(match_id, seq, author, kind)` is unchanged.

### Q010-ACCESS
**Decision:** commentary has no access rule of its own: it travels with the event it
belongs to, through the same readers (`CatchUp`, `GetMatchReplay`), whose `require_viewer`
admits a seat's holder, or anyone for an exhibition (BG-67). A seat cannot read another
guest's match, so it cannot read its commentary.

### Q011-WHERE-IT-IS-WRITTEN
**Decision:** `MatchRepository.append` takes the `remarks` and writes them with the events,
rather than a second method called beside it. **Rationale:** the events and their commentary
are one write with one set of checks (version, command id), in memory and in PostgreSQL;
the commentary can never be written for events that were refused, and `append`'s result is
already what the use case publishes.
