# backgammon-server

The backgammon server. It turns what players, bots and later LLM clients ask for into
commands for the rules engine, keeps every match as an event log, and checks who may do
what. It depends on `backgammon-engine` only; FastAPI arrives with the delivery layer
(BG-23) and PostgreSQL in M3.

The package follows the layers of ADR-002:

- `application/`: one class per use case (create a guest, resolve a session, start a
  match, handle a turn command, read a match snapshot), the ports they need as
  `Protocol`s, and their value objects. It knows no framework and no adapter.
- `infrastructure/`: the adapters behind the ports. In M2: an in-memory database with
  real commit and rollback, secure and seeded dice sources, the system clock, random ids
  and an in-process event bus.
- `main.py`: the composition root, wired by hand.

Each command is one unit of work: load the match's snapshot and newer events, decide with
the engine, append the events with the expected version together with the new snapshot,
commit, and only then publish. Dice are drawn from the dice source and committed as events
before anyone sees them; a repeated command id returns the original result; a stale turn
id is refused.

See `.knowledge/artifacts/architecture/architecture.md` (the server section) and ADR-002,
ADR-004 and ADR-005 next to it for the design.
