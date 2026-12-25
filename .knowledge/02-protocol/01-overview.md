# Wire Protocol Overview

`backgammon_protocol` (in `backend/protocol`) is the single definition of everything that crosses the network between the server and its clients: browsers, bots and, later, the MCP server. It holds Pydantic v2 models for every WebSocket message and for the REST bodies of the playable slice, the values those messages carry, mappers from engine values to them, and a JSON Schema export from which the TypeScript client is generated (ADR-005 and ADR-006, in `.knowledge/artifacts/architecture/`). This page explains how it is put together; the [handshake and reconnect](02-handshake-and-reconnect.md) page follows a connection, and the [message reference](03-message-reference.md) lists every message and field.

## Where it sits

The protocol depends on the engine and Pydantic, and on nothing else. It is the delivery edge's contract (ADR-002): the server's `api/` layer reads client frames with it and writes server messages with its mappers, while the server's `application/` layer works with engine values only and never imports it. Two import-linter contracts in the root `pyproject.toml` keep the engine from importing the protocol and the protocol free of frameworks and of the other platform packages; the server's ticket (BG-21) adds the third, which keeps `application/` away from it.

```mermaid
flowchart LR
    engine["backgammon_engine: rules, states, events, graphs"]
    protocol["backgammon_protocol: models, mappers, schema"]
    api["server api/: REST and WebSocket"]
    app["server application/: use cases"]
    schema["contracts/openapi.json"]
    client["TypeScript client and Zod schemas"]
    protocol --> engine
    api --> protocol
    api --> app
    app --> engine
    protocol -. "JSON Schema export" .-> schema
    api -. "OpenAPI document" .-> schema
    schema -. "code generation" .-> client
```

## Two unions

Every WebSocket frame is one JSON object whose `type` names its message. On a match's socket the client sends a `ClientMessage` and the server a `ServerMessage`; on the Bot API's socket (BG-50) the bot sends a `BotClientMessage` and the server a `BotServerMessage`. All are unions discriminated on `type`, so a reader knows at once which model a frame is.

| Union | Messages |
|---|---|
| `ClientMessage` | `hello`, then the game commands `roll`, `submit_play`, `offer_double`, `respond_double`, `offer_resign`, `respond_resign` and `ready` |
| `ServerMessage` | `snapshot`, `event`, `ack`, `error`, `presence` and `decision_required` |
| `CommandMessage` | The seven game commands: every client message but `hello` |
| `BotClientMessage` | `hello`, and `command`: a `CommandMessage` in an envelope that names its match |
| `BotServerMessage` | `decision` (with the match view and the numbered plays), `ack` and `error`, each naming its match |

Every game command carries a `cmd_id`, which makes it idempotent, and the `turn_id` of the decision it answers, which makes a late command detectable. `hello` carries neither: it opens a connection rather than acting on the match. Each engine command a seat can send has exactly one message: `roll` is `Roll` (the server draws the dice), `respond_double` is `TakeDouble` or `DropDouble`, `respond_resign` is `AcceptResignation` or `RejectResignation`, and `ready` is `StartGame` (the server rolls the opening). `CreateMatch` is a REST request, and `Forfeit` comes from the server. A bot sends the same commands, over REST as they are and on its socket in their envelope, so one seat contract serves browsers and bots alike (the [Bot API](06-bot-api.md) page).

The match events have a union of their own, `MatchEvent`, one model per engine event, which `event` messages carry.

## Strict, frozen and closed

The models are the contract both sides check, so a model accepts exactly what its JSON Schema states:

- **Strict.** Nothing is coerced: `"17"` and `17.5` are not integers, `1` is not a boolean, and a missing field is an error.
- **Closed.** A field the model does not declare is refused, never ignored.
- **Every key present.** A value that does not apply is `null`; no key is ever left out.
- **Frozen.** A model is an immutable, hashable value.
- **One spelling.** A move's points are written `from` and `to`, their only names on the wire, although Python calls them `from_point` and `to_point` (`from` is a keyword).

The cross-field rules of `decision_required` (a graph exactly for a play decision, the actions its kind allows) are the only checks the JSON Schema cannot express; the Python models enforce them, and the server builds decisions with a mapper that cannot break them.

Wire data is validated in JSON mode, with `parse_client_message`, `parse_server_message` or a model's `model_validate_json`. Strict JSON mode reads arrays into tuples and text into UUIDs and dates; strict Python-mode validation of a dictionary decoded from JSON would refuse them. FastAPI validates request bodies in Python mode, so a REST request body keeps to text, numbers, booleans and nested models, as `CreateMatchRequest` does.

## Ids and numbers

| Value | What it is | Who chooses it |
|---|---|---|
| `cmd_id` | A UUIDv7 in canonical text: 36 lower-case characters with hyphens, version digit 7 and variant digit 8, 9, a or b | The client, before the first send; a resend keeps it |
| `turn_id` | An integer from 0 that names a decision; the command that answers it echoes it | The server: the `seq` of the last event when the decision was issued |
| `seq` | An event's position in the match's log, from 1, without gaps | The server's log |
| `play_id` | A legal play's index in the graph's plays, and the id of its leaf | The engine |
| `match_id`, user ids | Opaque, URL-safe text of 1 to 64 characters | The server |

A UUIDv7 starts with the 48-bit Unix time in milliseconds, so the ids a client creates are ordered by time, which keeps the server's unique index on command ids compact. Python 3.13 has no `uuid.uuid7()`, and the server never creates command ids: it only checks them, with the standard library's `uuid` (version 7, RFC 4122 variant). The text is checked too, because the server answers with the id in `ack` and `error`, and a client matches the answer to its command by comparing the text.

## What a client never computes

The client holds no game rules (ADR-003), so the messages carry everything it would otherwise have to work out:

- **The state after every event.** An `event` message carries the event, for animations, sounds and the move list, and `state`, the match after it. A client replaces its view with `state`; it never applies an event itself, so it never needs a copy of the engine's `evolve`, and the animation queue never shows a state the server did not send (BG-28).
- **The actions it may take.** `decision_required` lists the command types the acting side may send now. Whether a side may double depends on the Crawford game, the cube's owner and its maximum; the server asks the engine's decider, and the action bar shows what the list says.
- **Every legal way to play.** A play decision carries the legal-move graph of the roll: nodes, edges and leaves with their play ids, in the shape of `contracts/fixtures/play-graphs.json`. A node carries no position. Its position is the game's board after the moves of any path to it, and the client draws it by applying each edge's move as it walks: one checker from `from` to `to`, and, when `hit` is set, the opposing checker on that point to its bar. This is drawing a move the server describes, not deciding one, and the client needs it anyway to animate `play_made`. Positions in every node would add 125 bytes each: 70% more for a typical graph.

## Versions and compatibility

`PROTOCOL_VERSION` is 2: version 2 came with the Bot API, whose `LIMIT_REACHED` joined the error codes (BG-50). `hello` keeps its shape in every version, so a server can always read the version a client speaks, and refuse one it does not with `UNSUPPORTED_PROTOCOL_VERSION`. A server speaks one version.

Because every model is closed, the rules for a change are:

| Change | Server to client | Client to server |
|---|---|---|
| A new optional field | Breaking: older readers refuse an unknown field | Compatible: older clients never send it |
| A new message type, or a new value of a closed set | Breaking | Compatible, unless the server also sends that set back: a new `WinLevel` would reach clients in events |
| A field removed, renamed or narrowed; a new required field | Breaking | Breaking |
| A value removed from a closed set that no message ever carried (`registered` in `UserKind`, BG-52) | Compatible | Compatible |

Every breaking change bumps `PROTOCOL_VERSION`. The frontend and the server ship together; the bot SDK pins the version it speaks (`backgammon_bot.PROTOCOL_VERSION`), and a test fails when the protocol's own moves.

## The mappers

The server never assembles a wire value by hand: `api/` passes engine values to `backgammon_protocol.mappers`.

| Function | From | To |
|---|---|---|
| `match_view(state)` | `MatchState` | `MatchView`, field for field, with the game's Position ID |
| `match_snapshot(match_id, seq, seats, state)` | The server's id, the last `seq`, the seats, a `MatchState` | `MatchSnapshot` |
| `match_event(event)` | Any engine event | Its `MatchEvent` |
| `event_message(seq, event, state)` | An event, its `seq` and the match after it | `EventMessage` |
| `play_graph_view(graph)` | `PlayGraph` | `PlayGraphView` |
| `decision_message(state, side, turn_id=..., deadline=None)` | A `MatchState` and the side that must act | `DecisionRequiredMessage`; `NoDecisionError` if the side has nothing to decide |
| `bot_decision(match_id, state, side, turn_id=..., deadline=None)` | The match's id, a `MatchState` and the side a bot plays | `BotDecision`: the same kind and actions, with the match view and the numbered legal plays instead of the graph (BG-50) |
| `error_code(error)` | An engine error | Its `ErrorCode`; anything unexpected is `INTERNAL_ERROR` |
| `settings_view`, `game_view`, `checker_move_view` | Their engine values | Their views |

The engine's enums map through explicit tables (`SIDES`, `PHASES`, `WIN_LEVELS`, `CRAWFORD_STATUSES`, and `ACTIONS` from engine commands to command types). The wire owns its vocabulary: a renamed engine value fails a test instead of changing the contract.

`decision_message` reads the kind from the phase and the graph from the roll, and finds the actions by asking the engine's `MatchDecider.decide` about a plausible command of each kind the phase accepts. The cube's rules are therefore the engine's alone; a test fails when the transition table gains a command the mapper does not know.

## The JSON Schema

`json_schemas(ref_template=...)` returns every schema definition by name: the unions `ClientMessage`, `ServerMessage`, `MatchEvent`, `CommandMessage`, `BotClientMessage` and `BotServerMessage` (each a `oneOf` with a `discriminator` on `type`), the REST bodies, and every model and named type they use, 88 in all. Each closed set and id is a named definition (`Side`, `Phase`, `CommandId`, `TurnId`), so the generated TypeScript has named types to brand. Field docstrings become the schema's descriptions, and the generated code's comments.

`export_json_schema()` writes them as one JSON Schema document (draft 2020-12) with sorted keys: the same text in every run, every process and every hash seed, which a test checks in two fresh processes. The server's `export-contracts` command calls `json_schemas(ref_template="#/components/schemas/{model}")` and merges the result into `contracts/openapi.json` (next section); the protocol commits no schema file of its own.

## The contract file and the TypeScript client

`contracts/openapi.json` is the whole wire contract in one document (ADR-006, BG-25): the REST API's OpenAPI document, as the server serves it at `/api/v1/openapi.json`, with every schema of `json_schemas()` added to its components, so the WebSocket unions `ClientMessage`, `ServerMessage` and `MatchEvent` and everything they use sit beside the REST bodies, 95 schemas in all. A schema both define must be the same, or the export fails; the protocol's rule that every key is present, with no default, keeps FastAPI's copy and the protocol's identical. OpenAPI has no channels: this chapter says which socket carries which union.

From that document, `@hey-api/openapi-ts`, pinned exactly, generates the frontend's client into `frontend/src/shared/api/generated/`: a type and a Zod schema per wire type, an SDK whose responses are parsed with Zod, and TanStack Query options. Both are committed and never edited by hand; `make gen-types` regenerates them, and `make check-types` (in `make check`, and CI's "Contract drift" job) fails when they differ from what the sources generate. After any change to a model of this package, run `make gen-types` and commit the result with the change.

The generated Zod schemas check what the models check, required keys, `null` only where allowed, types without coercion, formats, ranges, closed sets and discriminators, with one difference: an object drops a field it does not know instead of refusing it. The browser therefore tolerates a new optional field, while the Python models, and the bots built on them, refuse it; the compatibility rules above still count it as breaking. Vitest checks that every golden fixture parses with the generated schema it names and loses nothing.

## The golden fixtures

`contracts/fixtures/protocol-messages.json` holds examples of every client message, every server message, every match event, every decision kind and every REST body: a snapshot, a graph (ADR-003's 6-1 example), the Bot API's messages and bodies, and 65 fixtures in all. They are generated from real engine states, driven by commands through the decider and mapped by the protocol's mappers, so every example is one the server can send. Each fixture names the schema its value validates against; pytest checks every value against its model, and Vitest checks them against the generated Zod schemas (BG-25). `contracts/README.md` describes the format.

The file is never edited by hand. A test fails when it differs from what the generator writes now; check the change (a breaking one bumps the version), then regenerate it from the repository root:

```bash
PYTHONPATH=backend/engine/tests uv run python backend/protocol/tests/protocol_fixtures.py
```

The ten graphs of `contracts/fixtures/play-graphs.json` are protocol graphs too: a test checks that each one validates as a `PlayGraphView` and equals what the mapper writes for its golden position.

## How it is checked

- **Frames written by hand.** Every message type, event and DTO reads from a hand-written frame and writes back the same JSON; the strictness rules, the discriminator errors and the decision rules each have their refusals.
- **Mappers against expectations written by hand.** States reached through the decider map to views written out by hand; every engine event maps to its hand-written frame; every phase, and every reason the cube may not be turned, gives the expected actions.
- **Properties** (Hypothesis): any message reads back from its own JSON, equal, and writes the same text again; a wire graph keeps every node, edge and play of the engine's graph, for random positions and rolls; along random walks through matches, every event, state and decision maps and reads back, and every decision lists exactly the command types the decider accepts. The graph and walk properties run a quarter and a twentieth of the active profile's examples.
- **Mutations.** Six bugs planted one at a time (a dropped `hit`, a missing double, reversed actions, an event's `seq` off by one, duplicate actions allowed, upper-case command ids allowed) are each caught.
- **Coverage.** The package is at 100% line and branch coverage from its own tests.
