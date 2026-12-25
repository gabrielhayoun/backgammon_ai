# ADR-017: The live arena and watch-only connections

**Status**: Accepted

**Date**: 2026-12-25

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-004](ADR-004-event-sourced-match-decider.md) (an exhibition is an ordinary event-sourced match), [ADR-005](ADR-005-real-time-protocol.md) (one instance, one writer per match, the socket; its spectators were out of scope until now), [ADR-010](ADR-010-guest-only-identity.md) (guests only; a match is private to its seats, with the one exception below), [ADR-012](ADR-012-policy-agent-split-and-process-pool.md) (agents, the process pool, the fallback), [ADR-014](ADR-014-claude-opponent-and-cost-controls.md) (the guards of paid models, which exhibitions reuse)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-67/spec.md`, `.knowledge/artifacts/tickets/BG-67/plan.md`, `.knowledge/artifacts/tickets/BG-65/spec.md`, `.knowledge/artifacts/tickets/BG-63/spec.md`

## Context

People want to watch the AIs play each other: Claude Opus against Claude Haiku, Claude against TD-Gammon, TD against Random (FR-211, FR-312, US-18, US-19). Four things stand in the way:

- **A match needs a person.** Every match so far has a guest in one seat, and only the holders of a seat read a match, replay it or connect to its socket (ADR-010, ADR-005).
- **Bots think in a shared process pool.** A show that keeps the pool busy would make a guest's own bot wait (BG-63's note).
- **Bots are fast, people are not.** Two bots finish a match in seconds, so nobody could follow it.
- **Some bots cost money.** The Claude seats are paid calls under the operator's guards (ADR-014, BG-65); a show must not open a second way to spend that the guards do not already bound.

The blueprint's first answer was a scheduler that keeps a few matches between built-in bots going by itself, never Claude. The owner changed it on 2026-12-25: a person starts each match, between any two bots of the catalogue, Claude included, and the owner makes models play each other and records the games to compare them.

## Decision

1. **An exhibition is an ordinary match with a flag.**
   - It is a match between two bots of the catalogue, started by a guest (`POST /api/v1/arena/matches`) and stored like every match: its events, its snapshot, its history rows, its replay and the win-probability chart all work on it.
   - Its row names the guest who started it (`matches.exhibition_by`, null for every other match). The one column is the flag and what the per-guest limit counts. Only the start of an exhibition writes it: no request, token or command line can set it, and a watcher is admitted only when both seats are held by bots as well, whatever the flag says.
   - Colours only label the sides; the opening roll decides who moves first. A bot may hold both seats.
2. **An exhibition is public; nothing else is.** Anyone with a session may watch it and read its snapshot, its catch-up and its replay (`require_viewer`, `require_reader`). It holds no person's data, since both seats are bots. A guest's own match, an operator's match and a guessed id stay private to their seats.
3. **A watcher is a connection without a seat.**
   - It uses the match's socket, `/ws/matches/{id}`, with the same session cookie and Origin allowlist as a player. A principal that holds no seat is admitted as a watcher when the match is an exhibition, and is refused with 4403 otherwise, as before.
   - It says `hello`, and the server answers with `welcome` (role `watcher`, the fixed perspective, White at the bottom, and the two players), then the catch-up and the presence a player gets, then every event in order.
   - It never receives `decision_required` and builds no match session. It sends `hello` and nothing else: every command it sends is parsed and refused with `FORBIDDEN`, and is never applied.
   - Its messages are a new union, `WatcherMessage`, beside `ServerMessage`, so the union that players' clients parse does not change and `protocol_version` stays 2.
4. **The arena has its own pool and its own pace.**
   - The match sessions seat each bot through a seating that routes by the match's row: an exhibition's seats are built by the arena's seating, over a `PolicyPool` of the arena's own (`BG_ARENA_WORKERS`, 2 by default, started on first use), and every other seat by the guests' seating. A guest's bot never waits behind the show.
   - Every agent of the arena's seating is paced: each decision takes at least `BG_ARENA_PACE` seconds (1.5 by default; a roll and a play are two decisions). The pace runs beside the decision, so it delays the seat, never the pool, and never counts against the decision's deadline. Claude's seats are paced the same.
   - The pace is the operator's setting, not the request's.
5. **Limits keep the show from hurting the product.** Starts are checked and recorded one at a time. An exhibition is in progress while it is unfinished and was written in the last ten minutes.
   - The arena holds at most `BG_ARENA_MATCHES` exhibitions in progress (2 by default; 0 turns the arena off); a guest has one; at most `BG_ARENA_PAID_MATCHES` (1) have a paid seat. Past a limit a start is refused with 409 `LIMIT_REACHED`. A guest's starts also count against an hourly limit (429).
   - A watcher is admitted below 100 watchers per match and 10 per client address; past them the socket closes with 4429.
6. **Paid seats are bounded by BG-65's guards, not by new ones.** Each seat is checked through the catalogue's `seat_of`, so a paid bot is offered only while the operator's kill switch is off and the day's budget in dollars allows a call (409 `BOT_UNAVAILABLE` otherwise); a running exhibition's paid seat falls back to the heuristic bot at its next decision when the switch or the budget says so; the daily cap is shared with every guest's match against Claude and is never passed; each seat plays at the difficulty its side chose. The owner's cap of 100 euros a day (100 dollars) bounds the show.
7. **Restart and retention.** An exhibition unfinished at a restart is resumed by the startup sweeper, like any bot match, since its seats are agent seats. Finished exhibitions are kept as stored matches; the list is bounded by its limit, and pruning old ones is left to a later decision.

## Rationale

- **One flag instead of a second kind of match.** Everything that makes a match useful (the log, the replay, the history of a bot, the chart) already works on a stored match; an exhibition adds one column and one rule of access, and nothing is copied.
- **Public by construction, not by configuration.** An exhibition can be public because it holds no person's data, and the flag is set by one use case that only seats catalogue bots; a second check at watch time makes a forged flag useless.
- **A new union instead of a role field.** Adding `welcome` to `ServerMessage` would change the exhaustive parser of every player's client; a separate `WatcherMessage` leaves them alone, and gives the watch page a type with no way to send a command.
- **Its own pool, and a pace beside the decision.** The pool is the only resource the show and the guests share; separating it is cheaper than a priority scheme. Pacing beside the decision is what keeps a slow bot slow and a quick bot followable, and it cannot eat a deadline.
- **Reusing the guards.** The owner's worry is spend. The shared cap, the kill switch and the deadline already bound a Claude seat whatever starts it, so an exhibition only needs to bound how many paid seats play at once.
- **No scheduler.** A person starts each match, so nothing spends or burns CPU unattended, and the owner picks the pairs to compare.

Alternatives considered:

- **A scheduler that starts bot matches by itself, never Claude** (the blueprint's): rejected by the owner, who wants Claude against Claude, and unattended it burns CPU and, with Claude, money.
- **A separate table of exhibitions with its own events:** rejected; it would copy the match machinery and lose the replay.
- **`welcome` in `ServerMessage`:** rejected for the ripple above.
- **A shared pool with a queue-length rule** (the blueprint's "the scheduler yields to guests"): rejected; a pool of its own cannot starve a guest and needs no rule.

## Consequences

### Positive

- A person can watch any two bots play, live and afterwards, with the chart and the replay of every match.
- The cost of the show is bounded by the guards that already bound Claude, and the CPU cost by the arena's workers, its match limit and its pace, all of which the operator sets (`BG_ARENA_MATCHES=0` turns it off).
- The contract change is additive: a new route, a new union, a new column.
- Recorded exhibitions between models are the data for comparing them.

### Negative

- Exhibitions are public, which is a deliberate exception to "a match is private to its seats"; the exception is one flag and one check, tested for each way to try.
- A second process pool is a second set of idle-until-used workers, with the TD champion loaded in each.
- Finished exhibitions are never pruned for now; the limits bound how many are made, not how long they stay.
- The limits that count in-progress exhibitions rest on the time of the last write, so a stalled exhibition holds its place for ten minutes.

### Neutral

- The arena is one process (ADR-005); with several instances, the limits and the watcher counts would need shared state, as the rest of the server's in-memory limits would.
- The watch page, the arena list and their tests are BG-71's and BG-72's.

## Related Guidelines

**Guidelines (Y###) - what to follow:**
- **Y103, Y104**: the seating, the pace and the use cases take their collaborators through their constructors.
- **Y221, Y225, Y235**: the channel's fan-out stays non-blocking, and each watcher has a bounded queue that closes a slow one.

**Anti-patterns (Z###) - what to avoid:**
- **Z304, Z305**: the limits and the refusals are tested at their edges, with fakes, not mocks.

## References

- `.knowledge/02-protocol/02-handshake-and-reconnect.md` (the watcher's part of the handshake)
- `.knowledge/02-protocol/04-rest-api.md` (the arena's routes)
- `.knowledge/03-ai/07-claude.md` (the guards an exhibition reuses)
