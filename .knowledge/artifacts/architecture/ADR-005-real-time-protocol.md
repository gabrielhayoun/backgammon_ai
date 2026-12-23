# ADR-005: Real-time protocol

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-003](ADR-003-legal-move-graph.md) (the graph inside `decision_required`), [ADR-004](ADR-004-event-sourced-match-decider.md) (the log behind `seq`), [ADR-006](ADR-006-contract-codegen.md) (where the messages are defined); ADR-010 (auth and sessions, planned), ADR-012 (Policy/Agent split and the process pool, planned)

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Context

Backgammon is turn-based, but online play still has to feel live: both players and the spectators see each move as it happens, with animations, presence and, from M4, chat. Some clients cannot hold a socket open. An LLM acting through MCP tool calls works one request at a time, and simple bots are easier to write against plain HTTP.

Connections are unreliable. Phones drop and reconnect, a command may be sent twice after a timeout, a click can arrive after the turn it was meant for has ended, and a free host may put the server to sleep.

Several actors can act on one match at the same moment (two seats, bots, and later clocks), and the result must still be one ordered history. The platform runs as a single instance, and a broker such as Redis would add cost and moving parts.

## Decision

1. **Endpoints.**
   - REST under `/api/v1` for everything that is not live play.
   - WebSockets: `/ws/matches/{id}` for the players and spectators of one match, `/ws/lobby` for challenges and presence, and `/ws/bot` for bots that prefer a socket.
   - REST long-polling for bots and MCP: `GET /api/v1/bot/decisions?wait=30` waits up to 30 seconds for a decision one of the bot's seats owes, and `POST /api/v1/bot/matches/{id}/commands` sends a command under the same rules as the socket.
2. **Messages are discriminated unions** on a `type` field, defined once in `backgammon_protocol` (ADR-006).
   - Client to server: `hello` (`protocol_version`, `last_seq`), `roll`, `submit_play` (`play_id`), `offer_double`, `respond_double` (take or drop), `offer_resign` (`level`), `respond_resign` (`accept`) and `ready`. Every game command carries a `cmd_id`, a UUIDv7 created by the client, and the `turn_id` it acts on.
   - Server to client: `snapshot`, `event` (with its `seq`), `ack` (`cmd_id`, `duplicate`), `error` (`cmd_id`, `code`), `presence`, and `decision_required` (`turn_id`, `kind`, and optionally `graph` and `deadline`), which only the acting seat receives.
3. **Ordering.** Every event of a match carries its `seq`, its gap-free position in the match log (ADR-004). Clients apply events in `seq` order and remember the last one they applied.
4. **Reconnect.** On connecting, the client sends `hello` with its `last_seq`. If 200 events or fewer were missed, the server replays them; otherwise it sends a `snapshot`. Then it re-sends the pending `decision_required` if this seat has to act.
5. **Idempotency and staleness.** A command whose `cmd_id` was already processed gets the same `ack` again, marked as a duplicate, and changes nothing; a unique `(match_id, cmd_id)` constraint backs this up. A command whose `turn_id` is not the current turn is refused with `STALE_TURN`.
6. **One writer per match.** Each active match has one `MatchSession` actor that owns its state and takes commands one at a time from an asyncio queue, whatever their source: WebSocket, REST, timers, or bot decisions, which come back through the same queue. Each command is one unit of work (ADR-004), and events are published only after the commit.
7. **Sleeping hosts.** A session is rebuilt lazily from the snapshot and the log on the first `hello` or command, and a sweeper resumes bot games at startup.
8. **No Redis.** Events fan out to subscribers inside the process. If more than one instance is ever needed, PostgreSQL `LISTEN`/`NOTIFY` is the upgrade path, and the expected-version append already rejects a second writer.

A command as it travels, for illustration:

```json
{
  "type": "submit_play",
  "cmd_id": "01a29b0c-3c00-7a4e-8f21-3b6d9c0e5a17",
  "turn_id": 17,
  "play_id": 4
}
```

## Rationale

- **WebSockets for people.** One connection carries traffic both ways with low latency, and FastAPI and browsers support it natively. Server-sent events would need a second channel for commands.
- **Long-polling for bots and LLMs.** An MCP tool call is a request and a response. Long-polling lets a tool such as `wait_for_turn` block until something happens without a socket, works through proxies, and keeps the bot SDK simple. The commands and events are the same as on the socket, so there is still one seat contract.
- **Command ids chosen by the client.** The id exists before the first send, so a retry is always safe. UUIDv7 ids are ordered by time, which keeps the unique index compact.
- **Turn ids** stop a late click from applying to a turn the player never saw, such as a double offered just as the opponent's turn began.
- **Sequence numbers** give each match a total order, make gaps detectable, and give a reconnect its resume point.
- **The replay threshold** keeps reconnects cheap: a few hundred small events cost less than a snapshot and let the client animate what it missed, while beyond that a snapshot is smaller and faster. 200 is a starting value, to be tuned by measurement.
- **An actor rather than locks.** With one writer per match, two commands can never decide on the same state. Matches are independent, so there is no global lock, and the queue gives natural back-pressure.
- **One instance, no broker.** In-process fan-out is enough for one instance, costs nothing and suits free hosting, and PostgreSQL is already there if that changes.

## Consequences

### Positive

- Reconnects and duplicate commands have defined outcomes, covered by end-to-end tests from M2.
- Browsers, bots and LLMs share one set of commands and events.
- There are no race conditions inside a match.
- A match survives restarts and sleeping hosts.

### Negative

- A single instance is both a ceiling and a single point of failure.
- Actors need lifecycle management: creation, eviction when idle, recovery after a crash.
- Every client must handle sequence gaps, retries and resyncs; the frontend's `WsClient` and the SDK's `BotRunner` contain that logic so applications do not repeat it.
- Every breaking change to a message needs a `protocol_version` bump.
- Long-polling holds one HTTP connection per waiting bot.

### Neutral

- Chat, presence and spectators use the same sockets, and clocks (M6) use the `deadline` field.
- Socket and bot authentication (a session cookie with an Origin allowlist, hashed Bearer tokens) is the subject of ADR-010.
- How built-in bots run outside the event loop is detailed in ADR-012.

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **Y222-COMMAND-PATTERN**: commands carry their own ids and are processed one unit of work at a time.
- **Y221-OBSERVER-PATTERN**: subscribers receive a match's events after each commit.
- **TY106-DISCRIMINATED-UNIONS**: messages are unions on `type`.
- **TY400-EXHAUSTIVE-CHECKS**: the client handles every message type, and the compiler checks it.
- **TY405-VALIDATE-BOUNDARIES**: every frame is parsed with the generated Zod schemas.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **PZ113-MIXED-SYNC-ASYNC**: the session is async throughout; CPU-bound bot policies run in a process pool and answer through the queue, so the event loop never blocks.
- **PZ203-SHARED-MUTABLE-REFS**: a match's state has a single owner, its session.

## References

- [RFC 6455: The WebSocket Protocol](https://www.rfc-editor.org/rfc/rfc6455)
- [RFC 9562: Universally Unique IDentifiers (UUIDv7)](https://www.rfc-editor.org/rfc/rfc9562)
- [PostgreSQL NOTIFY](https://www.postgresql.org/docs/current/sql-notify.html)
