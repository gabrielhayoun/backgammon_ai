# Spec: Wire protocol package

**File:** `.knowledge/artifacts/tickets/BG-19/spec.md`
**Task ID:** BG-19
**Created:** 2026-12-24
**Status:** Implemented

---

## Overview

- **Summary.** Create `backend/protocol`, the `backgammon-protocol` workspace member whose package `backgammon_protocol` is the single definition of the wire contract (ADR-005, ADR-006). It holds Pydantic v2 models for every WebSocket message of the playable slice, as two discriminated unions on `type` (client to server, server to client), and the REST bodies of the slice; the DTOs those messages carry (the match snapshot, the match events and the legal-move graph); mappers from engine values to those DTOs; a deterministic JSON Schema export that BG-25 turns into `contracts/openapi.json`; and golden protocol fixtures in `contracts/fixtures/` that pytest validates now and Vitest validates from BG-25.
- **Problem.** The server (BG-21 to BG-24), the frontend (BG-26 to BG-28), the bot SDK (M3) and the MCP server (M4) must agree on every frame. Without one definition, the two sides drift apart and the drift shows only at runtime. The contract must also keep the rules out of the client (ADR-003, FR-108): whatever the client needs to know (which actions are open, which moves are legal, what the board looks like after an event) must be in the messages, so that TypeScript never has to work it out.
- **Goals.**
  - One strict, typed definition of every message, whose JSON Schema is exactly what the Python models accept.
  - DTOs that carry everything BG-26, BG-27 and BG-28 need, built by tested mappers from engine values, so the server never assembles wire data by hand.
  - A byte-stable schema export and generated golden fixtures, both pinned by tests, so any change to the wire shows up in review.
  - A documented compatibility policy for `protocol_version`, and a protocol chapter in the knowledge base.

## Success Criteria

- **S001-WORKSPACE-PACKAGE**: `backend/protocol` is a uv workspace member, `backgammon-protocol`, whose runtime dependencies are the engine and Pydantic only; `deptry` and `lint-imports` both pass, with a contract that keeps the engine from importing the protocol and one that keeps the protocol free of frameworks and of the other platform packages (AC 1).
- **S002-CLIENT-MESSAGES**: `hello` (`protocol_version`, `last_seq`), `roll`, `submit_play` (`play_id`), `offer_double`, `respond_double` (take or drop), `offer_resign` (`level`), `respond_resign` (`accept`) and `ready` parse and serialise as the `ClientMessage` union; every game command carries a `cmd_id`, a UUIDv7, and a `turn_id` (AC 2).
- **S003-SERVER-MESSAGES**: `snapshot`, `event` (with `seq`), `ack` (`cmd_id`, `duplicate`), `error` (`cmd_id`, `code`, `STALE_TURN` among the codes), `presence` and `decision_required` (`turn_id`, `kind`, optional `graph` and `deadline`) parse and serialise as the `ServerMessage` union (AC 3).
- **S004-DTOS-AND-MAPPERS**: DTOs for the snapshot, the 15 match events and the legal-move graph (nodes, edges, leaves with their play ids), each built from engine values by a mapper with unit and property tests (AC 4).
- **S005-VERSION-AND-SCHEMA**: `PROTOCOL_VERSION` is 1; the JSON Schema of every union, and of the REST bodies, exports to the same bytes in every run and every process (AC 5).
- **S006-GOLDEN-FIXTURES**: `contracts/fixtures/protocol-messages.json` holds examples of every message type, every event, every decision kind, a snapshot, a graph and every REST body; each validates against its model and serialises back to the same data; the ten graphs of `play-graphs.json` validate as protocol graphs and equal the mapper's output (AC 6).
- **S007-TYPED**: `mypy --strict` passes with the Pydantic plugin on the protocol's code and tests (AC 7).
- **S008-TESTED**: every message type parses and serialises (parametrised); discriminator errors are reported; the mappers are tested on engine values; generated messages round-trip through JSON (Hypothesis); the protocol package is at 100% line and branch coverage and the backend stays above 90% (Testing Requirements, DoD).
- **S009-DOCUMENTED**: reST docstrings on every public module, class and function; a new knowledge chapter, `.knowledge/02-protocol/` (overview, handshake and reconnect, message reference), mirrored into the docs site; `contracts/README.md` describes the new fixture file; `make docs` passes with warnings as errors (DoD).
- **S010-VALIDATED**: `make check`, `make test-properties`, `make docs`, `uv run lint-imports` and `uv run pre-commit run --files` on every created or changed file pass.

## Requirements Analysis

**Functional Requirements**

- **F001-PACKAGE**: `backend/protocol/` mirrors the engine's layout: `pyproject.toml` (`uv_build`, `requires-python >=3.13`, MIT), `README.md`, `src/backgammon_protocol/` with `py.typed`, and `tests/`. `dependencies` are `backgammon-engine` (a workspace source) and `pydantic>=2.14` (Q001, D002). `backgammon_protocol.__version__` is the installed distribution's version.
- **F002-WIRE-MODEL**: every model derives from `WireModel`, whose configuration is strict, frozen and closed: no coercion (`"17"` is not an integer), no extra field, no mutation, serialisation by alias, and attribute docstrings as schema descriptions (Q002, V001, V002).
- **F003-VOCABULARY**: the closed sets of the wire are `Literal` types with names, so each becomes a named schema definition: `Side`, `DieFace`, `Phase`, `WinLevel`, `CrawfordStatus`, `UserKind`, `PresenceStatus`, `Opponent`, `DoubleResponse`, `DecisionKind`, `CommandType` and `ErrorCode`; so are the ids and counts: `CommandId`, `TurnId`, `PlayId`, `NodeId`, `Identifier`, `PositionId` and `SlotCounts` (M001, M002, Q011).
- **F004-COMMAND-ID**: a `cmd_id` is a UUIDv7 in its canonical text form: lower-case hexadecimal with hyphens, version 7, RFC 4122 variant. The text is checked against that form, and the parsed value is checked with the standard library's `uuid` (`version`, `variant`); no UUID library is added (Q004, V004).
- **F005-CLIENT-MESSAGES**: the eight client messages of M003, and `ClientMessage`, their union discriminated on `type`. The seven game commands share `cmd_id` and `turn_id`; `hello` has neither (M003, Q005, Q017).
- **F006-SERVER-MESSAGES**: the six server messages of M004, and `ServerMessage`, their union discriminated on `type` (M004).
- **F007-SNAPSHOT-DTOS**: `MatchView` (settings, phase, score, game number, Crawford status, the game, a pending resignation, the winner) and its parts, and `MatchSnapshot` (the server's match id, `seq`, the two seats and the view), which the `snapshot` message carries and the REST match endpoints return (M005, Q010).
- **F008-EVENT-DTOS**: one DTO per engine event, 15 in all, and `MatchEvent`, their union discriminated on `type`. An `event` message carries the event and `state`, the match view after it (M006, Q006).
- **F009-GRAPH-DTOS**: `PlayGraphView` has exactly the shape of `contracts/fixtures/play-graphs.json` (BG-10): nodes in id order with `id`, `dice_left`, `play_id` (a leaf's) and `edges` (`from`, `to`, `die`, `hit`, `target`); plays with `id` and `moves`. Nodes carry no position (M007, Q007, Q012).
- **F010-DECISIONS**: `decision_required` names the side that must act, the decision's `kind` and `actions`, the command types that side may send now; it carries the graph exactly when the kind is `play`. The model refuses inconsistent combinations (M008, V006, V007, Q008).
- **F011-REST-BODIES**: `CreateMatchRequest` (an opponent and a format: a match to N points, or a money session with or without the Jacoby rule), `MatchSnapshot`, `UserView`, `HealthResponse` and `ErrorResponse` (M010, Q013).
- **F012-PARSING**: `parse_client_message(data)` and `parse_server_message(data)` validate a JSON frame (`str` or `bytes`) in JSON mode and return the message; anything else raises `InvalidMessageError`, which says what is wrong and carries the frame's `cmd_id` when one can be read (L002, Q018).
- **F013-MAPPERS**: pure functions from engine values to DTOs: `settings_view`, `game_view`, `match_view`, `checker_move_view`, `play_graph_view`, `match_event`, `event_message`, `match_snapshot`, `decision_message` and `error_code` (C009, A003 to A010).
- **F014-DECISION-MAPPER**: `decision_message(state, side, *, turn_id, deadline=None)` builds `decision_required` from a match state: the kind from the phase, the actions from what the engine's decider accepts from `side` (L001), and the graph of the roll for a play. It raises `NoDecisionError` when `side` has nothing to decide (Q008).
- **F015-ERROR-CODES**: `ErrorCode`, the closed set of M009, shared by the `error` message and `ErrorResponse`; `error_code(error)` maps each engine error to its code (Q009).
- **F016-PROTOCOL-VERSION**: `PROTOCOL_VERSION: Final = 1`; `hello` keeps its shape in every version, so a server can always read the version a client speaks (Q003).
- **F017-SCHEMA-EXPORT**: `json_schemas(*, ref_template=...)` returns every schema definition by name: the three unions, the REST bodies and every model and named type they use, with references built from the template; `export_json_schema()` returns the canonical JSON text of a JSON Schema document holding them all (L003, Q014).
- **F018-ERRORS**: `ProtocolError`, the root of the package's errors; `InvalidMessageError(ProtocolError, ValueError)`; `NoDecisionError(ProtocolError, ValueError)` (C011).
- **F019-FIXTURES**: `contracts/fixtures/protocol-messages.json`, generated by `backend/protocol/tests/protocol_fixtures.py` from engine scenarios through the mappers; each fixture names its schema (M011, Q015).
- **F020-GRAPH-FIXTURES-AGREE**: every `graph` of `contracts/fixtures/play-graphs.json` validates as a `PlayGraphView` and equals `play_graph_view` of its golden position's graph; `contracts/README.md` and the legal-move graph page say that the protocol adopted the shape (Q007).
- **F021-IMPORT-CONTRACTS**: two import-linter contracts: the engine never imports the protocol; the protocol imports no framework, I/O stack or other platform package. The contract that keeps `backgammon_server.application` from importing the protocol is BG-21's to add (Q019).
- **F022-WORKSPACE-WIRING**: the shared files gain small, additive entries (Q020): the root `pyproject.toml` (ruff's `src`, pytest's `pythonpath`, coverage's `source_pkgs`, import-linter's `root_packages` and contracts, mypy's Pydantic plugin, `[tool.pydantic-mypy]` and `mypy_path`), the `Makefile` (`PY_PACKAGES`), `docs/conf.py`, `docs/index.md`, `.knowledge/index.md`, `AGENTS.md` and `.gitattributes`.
- **F023-DOCS**: `.knowledge/02-protocol/` with `index.md`, `01-overview.md`, `02-handshake-and-reconnect.md` and `03-message-reference.md`, mirrored into the docs site as "Wire protocol" (Q021).

**Non-Functional Requirements**

- **N001-BOUNDARIES**: the protocol imports the standard library, the engine and Pydantic only, does no I/O and keeps no state (ADR-002). It is a delivery-edge package: the server's `application/` never imports it.
- **N002-TYPES**: `mypy --strict` with the Pydantic plugin (`init_typed`, `init_forbid_extra`) passes; no `Any` in the package's own signatures (PY109); `Final` constants (PY108); `Literal` closed sets (PY107).
- **N003-ONE-CONTRACT**: what the Python models accept is what their JSON Schema states (types, ranges, lengths, patterns, closed sets, required fields, no extra fields). The only rules the schema cannot express are the cross-field checks of `decision_required` (V006, V007), which the Python models alone enforce, and the documentation says so.
- **N004-DETERMINISM**: the schema export and the fixture file are byte-stable: the same text in every run, every process and every hash seed.
- **N005-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401, PY403); model fields are documented by attribute docstrings, which also become the schema's descriptions (and the generated TypeScript's comments); examples in function docstrings run as doctests (PY405, Y413).
- **N006-COVERAGE**: `backgammon_protocol` at 100% line and branch coverage; the backend gate (90%) and the engine gate (100% branch) stay green.
- **N007-CI-TIME**: the new properties scale with the active Hypothesis profile and add a few seconds to the CI backend job; measured before and after.
- **N008-FRAME-SIZE**: the largest message, `decision_required` with a graph, fits one WebSocket frame: over 28,529 graphs of 300 seeded random games, the graph's compact JSON had a median of 2.97 KB, a 99th percentile of 70 KB and a maximum of 403 KB (a 2-2 with 1,193 nodes, 3,604 edges and 854 plays). An `event` message is about 540 bytes, so a replay of 200 events is about 108 KB.

**Dependencies**

- **D001-ENGINE**: the match commands, events, decider, transition table and state (BG-12), the legal-move graph and its ids (BG-10), the codecs (BG-11), and the board, dice, cube and play value objects (BG-7); the golden and graph fixtures and the engine's test helpers (`match_builders`, `strategies`, `graph_fixtures`), which pytest's `pythonpath` already exposes.
- **D002-PYDANTIC**: `pydantic>=2.14`, locked at 2.14.4 (uploaded 2026-11-19), with `pydantic-core` 2.50.5 (2026-11-19), `typing-inspection` 0.4.5 (2026-11-04) and `annotated-types` 0.8.0 (2026-07-23), all newly locked; `typing-extensions` 4.16.0 (2026-07-02) was already locked. Every one was uploaded at least 14 days before 2026-12-24 (checked with `https://pypi.org/pypi/<name>/<version>/json`). No dev tool is added.
- **D003-BG-10-SHAPE**: the graph shape of `contracts/fixtures/play-graphs.json` and its README section, which this ticket adopts (BG-10 Q010).
- **D004-DOWNSTREAM**: BG-21 and BG-22 (the application: turn ids, the acting seat, the import contract), BG-23 (REST routes over these bodies), BG-24 (the socket: parsing, acks, errors, replay), BG-25 (the OpenAPI document and the TypeScript client), BG-26 (`WsClient`, `GameSession`), BG-27 (`MoveGraph` walks `PlayGraphView`), BG-28 (animations from events and states), and the SDK and MCP server (M3, M4).
- **D005-PARALLEL-TICKETS**: BG-17 (`frontend/`) and BG-20 (`backend/ai`) are built at the same time in other worktrees and edit some of the same shared files; every edit here is small and additive, and the rebase that follows also re-locks `uv.lock` (R005).

**Edge Cases**

- **E001-INVALID-JSON**: a frame that is not JSON, or JSON that is not an object, is refused with `InvalidMessageError` and no `cmd_id`.
- **E002-MISSING-OR-UNKNOWN-TYPE**: a frame with no `type`, a `type` that names no message, or a `type` of the wrong JSON kind, is refused with the expected tags listed.
- **E003-WRONG-DIRECTION**: a server message sent to the server (or the reverse) is an unknown `type` for that union.
- **E004-NO-COERCION**: `"17"`, `17.5` and `true` are not integers; `1` is not a boolean; `17.0` is refused for every integer field except a die, where JSON Schema's integer also accepts it.
- **E005-EXTRA-FIELDS**: an unknown field is refused, in every model.
- **E006-NON-CANONICAL-COMMAND-ID**: upper-case digits, no hyphens, braces, a `urn:uuid:` prefix, version 4, the nil UUID and a non-RFC variant are refused; the parsed id always serialises to the canonical text.
- **E007-NO-MOVE-GRAPH**: a roll that allows no move never reaches `decision_required` (the match passes the turn), but its graph, a single root that is the leaf of the empty play, still maps and validates.
- **E008-LARGE-GRAPHS**: doubles give graphs of hundreds of nodes; the mapper handles them (N008).
- **E009-NO-GAME**: a new match, and a match between `GameStarted` and the next opening roll, have no game: `game` is `null`.
- **E010-RESIGNATION-AFTER-ROLLING**: a resignation offered after rolling keeps the dice in the view, and rejecting it gives the play decision back with the same graph.
- **E011-CRAWFORD**: in the Crawford game, a turn's actions do not include `offer_double`.
- **E012-CUBE-NOT-AVAILABLE**: a cube owned by the opponent, or at the match's maximum, removes `offer_double` too.
- **E013-MATCH-OVER**: a finished match has no decision: `decision_message` raises `NoDecisionError`.
- **E014-NOT-THIS-SIDE**: asking for the decision of a side that may not act raises `NoDecisionError`.
- **E015-MONEY-SESSION**: `length` is `null`; the Jacoby flag is carried in the settings.
- **E016-OPENING-TIE**: `opening_rolled` with `opener: null`.
- **E017-OTHER-PROTOCOL-VERSION**: `hello` with any version from 1 up parses, so the server can refuse an unsupported one with `UNSUPPORTED_PROTOCOL_VERSION` instead of a validation error.
- **E018-NAIVE-DEADLINE**: a `deadline` without a time zone is refused.
- **E019-ERROR-WITHOUT-COMMAND**: an `error` that answers no command (an unreadable frame, an unsupported version) has `cmd_id: null`.

**Out of Scope**

- The FastAPI routes and their status codes (BG-23), the socket endpoint, its close codes, replay and resync behaviour (BG-24), the OpenAPI document and the TypeScript client (BG-25).
- Computing `turn_id` and choosing the acting seat (BG-21, BG-22); this ticket only recommends a convention (Q005).
- Lobby, chat, spectator, bot-token and long-poll messages (M3, M4); a `forfeit` or `leave` client message.
- GNU Backgammon's Match ID on the wire (FR-111 is a Should, "UI later"); serving more than one protocol version at a time.
- Mappers from DTOs back to engine values, which the bot SDK will need (M3).

## Technical Approach

- **Strategy.** Test-first (Y415), from the bottom up: the package and its wiring; the base model and the vocabulary (the command id first); the snapshot and graph DTOs; the events; the messages and parsing; the REST bodies; the mappers, each checked against engine values; the decision mapper; the schema export; the properties; the fixtures; the docs.
- **Strict models.** Pydantic v2 in strict mode, frozen, closed to extra fields. Wire data is always validated in JSON mode (`validate_json`), where strict mode still reads arrays into tuples, strings into UUIDs and ISO 8601 text into datetimes; Python-mode validation of JSON-decoded dictionaries would refuse those (Q002, R002).
- **Named vocabulary.** PEP 695 `type` aliases (`type Side = Literal["white", "black"]`) give each closed set and id a named schema definition, so the generated TypeScript has named types to brand (TY107). The wire owns its vocabulary: the mappers translate the engine's enums through explicit tables, which tests keep exhaustive (Z200, Q011).
- **The client needs no rules.** Event messages carry the state after the event (Q006); decisions list the open actions, read from the engine's decider (Q008); graphs carry every legal path, and the client draws a node's position by applying the edges' moves to the game's board, as it must for animations anyway (Q007).
- **Fixtures and schema pinned by tests.** The export is canonical JSON with sorted keys; the fixture file is rendered by the graph fixtures' renderer and compared with the committed file; both are checked across processes.
- **Technology.** Pydantic 2.14 (models, `TypeAdapter`, JSON Schema), the standard library (`uuid`, `json`, `datetime`), the engine. Hypothesis and pytest in the tests.
- **Integration points.**
  - `backend/protocol/` (new package): `src/backgammon_protocol/` (`__init__.py`, `base.py`, `vocabulary.py`, `snapshot.py`, `graph.py`, `events.py`, `messages.py`, `rest.py`, `mappers.py`, `schema.py`, `errors.py`, `py.typed`) and `tests/`.
  - `contracts/fixtures/protocol-messages.json` (new), `contracts/README.md`.
  - The shared files of F022, and `.knowledge/02-protocol/` (new), `.knowledge/01-game-domain/04-legal-move-graph.md` (one sentence).
  - `uv.lock`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the protocol depends on the engine and Pydantic only; protocol models stay in `api/`)
- `ADR-003 - Server-authoritative legal-move graph` (the graph DTO, play ids, no rules in TypeScript)
- `ADR-004 - Event-sourced match decider` (events, `seq`, dice recorded before they are seen)
- `ADR-005 - Real-time protocol` (the messages, `cmd_id`, `turn_id`, `seq`, reconnect, `STALE_TURN`)
- `ADR-006 - Contract code generation` (Python as the source, the schema export, the shared fixtures, `protocol_version`)
- No new ADR: the decisions below refine ADR-005 and ADR-006 inside this package and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: one module per kind of wire value (vocabulary, snapshot, graph, events, messages, REST bodies), one for the mappers and one for the schema export.
  - Y102-SEPARATION-OF-CONCERNS and Z200-LEAKY-ABSTRACTION: the wire owns its vocabulary and shapes; engine internals reach it only through the mappers.
  - Y222-COMMAND-PATTERN: client messages are commands with their own ids.
  - Y314-MAGIC-NUMBERS: the version, the bounds and the canonical id pattern are named constants.
  - Y404-PARAMETRIZE, Y406-INTEGRATION-TESTS, Y407-TEST-DATA, Y412-TEST-HELPERS, Y413-DOCTEST, Y414-PROPERTY-TESTING, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:**
  - Z108-PRIMITIVE-OBSESSION: named id and count types rather than bare `int` and `str` in the schema.
  - Z113-SPECULATIVE-GENERALITY: no message the playable slice does not need, no inverse mappers, no version negotiation.
  - Z203-MISSING-ABSTRACTION: the engine computes legality and graphs; the protocol maps them and never re-implements them.
  - Z300-TESTING-IMPLEMENTATION, Z303-OVER-MOCKING: tests use real engine values and the shared fixtures.
  - Z304-MISSING-EDGE-CASES: E001 to E019, each with a test.
  - Z308-TEST-CODE-IN-PRODUCTION: strategies and the fixture generator stay in the tests folder.
- **Python:**
  - PY105-NEWTYPE and PY107-LITERAL-TYPES (through named aliases), PY108-FINAL, PY110-UNION-TYPES, PY118-STRICT-MODE, PY109-AVOID-ANY.
  - PY201-PUBLIC-API (`__all__` per module, re-exported by the package), PY302-PURE-FUNCTIONS (the mappers), PY319-IMMUTABLE-COLLECTIONS (tuples in every model), PY301-FROZEN-DATACLASSES (its Pydantic equivalent: frozen models).
  - PY400 to PY405 (docstrings), PY501-EXCEPTION-HIERARCHY, PY502-RAISE-FROM, PY507-CUSTOM-EXCEPTIONS, PY512-VALIDATION-EXCEPTIONS, PY513-ERROR-MESSAGES.
- **Python anti-patterns avoided:** PZ100-OVERUSE-ANY, PZ103-TYPE-CASTING-WITHOUT-VALIDATION (wire data is parsed, never cast), PZ106-UNTYPED-DICTS (models, not dictionaries, cross the package boundary), PZ206-MUTABLE-RETURN-INTERNAL.

## Detailed Component Design

- **C001-PACKAGE**: `backend/protocol/` (F001): `pyproject.toml`, `README.md`, `src/backgammon_protocol/__init__.py` (the public API, re-exported from every module's `__all__`, and `__version__`), `py.typed`, `tests/`.
  - **Follows:** PY200, PY201. **Avoids:** Z101.

- **C002-BASE**: `base.py`, `WireModel(BaseModel)`, with `ConfigDict(strict=True, frozen=True, extra="forbid", serialize_by_alias=True, use_attribute_docstrings=True)`. Models are hashable value objects; `model_dump_json()` writes the wire form.
  - **Follows:** PY300, PY319, Y102. **Avoids:** PZ214.

- **C003-VOCABULARY**: `vocabulary.py`, the named types of M001 and M002, the canonical command-id pattern and the `CommandId` checks (V004).
  - **Follows:** PY107, PY108, Y314. **Avoids:** Z108.

- **C004-SNAPSHOT-DTOS**: `snapshot.py`: `CheckerCounts`, `CubeView`, `ScoreView`, `SettingsView`, `GameView`, `MatchView`, `UserView`, `SeatsView`, `MatchSnapshot` (M005).

- **C005-GRAPH-DTOS**: `graph.py`: `CheckerMoveView`, `PlayView`, `GraphEdgeView` (a `CheckerMoveView` with its `target`), `GraphNodeView`, `PlayGraphView` (M007). `from` and `to` are aliases of `from_point` and `to_point` (Q012).

- **C006-EVENT-DTOS**: `events.py`: the 15 event DTOs of M006 and `MatchEvent`.

- **C007-MESSAGES**: `messages.py`: `PROTOCOL_VERSION`; the client messages of M003 over a shared `GameCommand` base (`type`, `cmd_id`, `turn_id`, so `type` comes first in the JSON), `ClientMessage`; the server messages of M004, `ServerMessage`; **A001-PARSE-CLIENT-MESSAGE**, `parse_client_message(data: str | bytes) -> ClientMessage`; **A002-PARSE-SERVER-MESSAGE**, `parse_server_message(data: str | bytes) -> ServerMessage` (L002).
  - **Follows:** Y222, PY512, PY513. **Avoids:** PZ103.

- **C008-REST-BODIES**: `rest.py`: `MatchToPoints`, `MoneySession`, `MatchFormat`, `CreateMatchRequest`, `HealthResponse`, `ErrorResponse` (M010). `MatchSnapshot` and `UserView` live in `snapshot.py`, since the socket uses them too.

- **C009-MAPPERS**: `mappers.py`, engine values to DTOs, pure (PY302):
  - **A003-MATCH-VIEW**: `match_view(state: MatchState) -> MatchView`, with `settings_view(settings)` and `game_view(game)`; a game's `position_id` is its board's Position ID with the side on turn on roll.
  - **A004-CHECKER-MOVE-VIEW**: `checker_move_view(move: CheckerMove) -> CheckerMoveView`.
  - **A005-PLAY-GRAPH-VIEW**: `play_graph_view(graph: PlayGraph) -> PlayGraphView`.
  - **A006-MATCH-EVENT**: `match_event(event: Event) -> MatchEvent` (L004).
  - **A007-EVENT-MESSAGE**: `event_message(seq: int, event: Event, state: MatchState) -> EventMessage`, where `state` is the match after the event.
  - **A008-MATCH-SNAPSHOT**: `match_snapshot(match_id: str, seq: int, seats: SeatsView, state: MatchState) -> MatchSnapshot`.
  - **A009-DECISION-MESSAGE**: `decision_message(state: MatchState, side: Side, *, turn_id: int, deadline: datetime | None = None) -> DecisionRequiredMessage` (L001).
  - **A010-ERROR-CODE**: `error_code(error: EngineError) -> ErrorCode` (M009).
  - The engine's enums map through public, read-only tables, one per enum (`SIDES`, `PHASES`, `WIN_LEVELS`, `CRAWFORD_STATUSES`), and `ACTIONS` maps each engine command a seat sends to its command type; tests check them against every member (Q011). `api/` uses them too, for instance to name a seat's side in `presence`.
  - **Follows:** PY302, Y313, Z203. **Avoids:** Z200, PZ106.

- **C010-SCHEMA-EXPORT**: `schema.py`: **A011-JSON-SCHEMAS**, `json_schemas(*, ref_template: str = "#/$defs/{model}") -> dict[str, JsonValue]`; **A012-EXPORT-JSON-SCHEMA**, `export_json_schema() -> str` (L003).

- **C011-ERRORS**: `errors.py`: `ProtocolError(Exception)`; `InvalidMessageError(ProtocolError, ValueError)`, with a public `cmd_id: UUID | None`; `NoDecisionError(ProtocolError, ValueError)`.
  - **Follows:** PY501, PY507, PY508, PY129.

- **C012-FIXTURES**: `backend/protocol/tests/protocol_fixtures.py` builds `contracts/fixtures/protocol-messages.json` (M011) from engine scenarios (L005), reusing the engine tests' `match_builders` and `graph_fixtures.render`; run it with `PYTHONPATH=backend/engine/tests uv run python backend/protocol/tests/protocol_fixtures.py`. `test_protocol_fixtures.py` validates the file, checks its coverage of the vocabulary and compares it with what the generator writes now.
  - **Follows:** Y406, Y407. **Avoids:** Z308.

- **C013-TEST-SUPPORT**: `backend/protocol/tests/protocol_strategies.py`, the Hypothesis strategies of L006, and `protocol_frames.py`, the frames written by hand of T001; the folder joins pytest's `pythonpath`, and every helper module carries the `protocol_` prefix so none shadows the engine's (Q020).

- **C014-WORKSPACE-WIRING**: the shared-file edits of F022, each listed in the plan's log.

- **C015-DOCS**: the chapter of F023, the master index entry, the `contracts/README.md` section and table row, the legal-move graph page's sentence on the wire format, the package README.

**Algorithms**

- **L001-DECISION-PROBING**: `decision_message(state, side, ...)`:
  1. The kind is the phase's (M008): `TURN_START` → `turn`, `AWAITING_PLAY` → `play`, `CUBE_OFFERED` → `double`, `RESIGN_OFFERED` → `resignation`, `GAME_OVER` → `next_game`; `MATCH_OVER` has none (`NoDecisionError`).
  2. For each command class the transition table accepts in the phase (`accepted_commands`) that has a client message, build a plausible command from `side` (`Roll` with any dice, `SubmitPlay` with play 0, `OfferResignation` at a single game, `StartGame` with a non-tied opening, the others with the side alone) and ask the engine's `MatchDecider.decide` whether it accepts it; an `IllegalCommandError` means the action is closed. `Forfeit` has no client message and is skipped; `CreateMatch` is never accepted after a match exists.
  3. The actions are the accepted commands' types (`TakeDouble` and `DropDouble` are both `respond_double`; `AcceptResignation` and `RejectResignation` both `respond_resign`; `StartGame` is `ready`), in the canonical order of `CommandType`. None means the side has nothing to decide (`NoDecisionError`).
  4. A `play` decision carries `play_graph_view(play_graph(board, side, dice))`.
  - The decider is the single source of what a side may do: the cube's rules (Crawford, ownership, the maximum) are never restated. Its cost is a few `decide` calls, of which the dearest computes the legal plays once.
- **L002-PARSE-ERRORS**: `validate_json` on the union's `TypeAdapter`; on `ValidationError`, raise `InvalidMessageError` from it, with a message naming the union and the first three problems (`loc` and message, joined), and with `cmd_id` read leniently: the frame is decoded with `json.loads`; if it is an object whose `cmd_id` is a valid `CommandId`, that id is kept, otherwise `None`.
- **L003-SCHEMA-EXPORT**: `TypeAdapter.json_schemas` over the roots (the three unions, then `CreateMatchRequest`, `MatchSnapshot`, `UserView`, `HealthResponse`, `ErrorResponse`) in validation mode with the given `ref_template`; every definition it returns is kept under its name, and every root that is not already a definition (the unions, whose schemas are `oneOf` with a `discriminator`) is added under its own name. `export_json_schema()` writes `{"$schema": <draft 2020-12>, "title": "Backgammon wire protocol, version 1", "$defs": json_schemas()}` with `json.dumps(..., indent=2, sort_keys=True)` (any character outside ASCII escaped) and a final newline.
- **L004-EVENT-MAPPING**: one small function per event shape, dispatched by a structural `match` on the engine event's class; the side-only events (`turn_passed`, `cube_offered`, `cube_taken`, `cube_dropped`, `resign_accepted`, `resign_rejected`, `match_forfeited`) share one function that takes the DTO class from a table. An exhaustiveness test maps one event of every class.
- **L005-FIXTURE-SCENARIOS**: the fixtures come from real engine states, driven by commands through the decider (`match_builders.create`, `run`, `submit`; `game_on` where an opening cannot reach a position quickly), so every state, event and graph in the file is one the engine produces. Each event message's `seq` is its position in its scenario's log; the `turn_id`s follow the convention of Q005; command ids are fixed UUIDv7s built from one timestamp and a counter.
- **L006-TEST-STRATEGIES** (tests): `command_ids()` (any 128-bit value with the version and variant bits forced to UUIDv7's); every client message from field strategies; server messages from DTO-level strategies (random counts, phases, scores, cubes, dice, users) and engine-level ones (graphs of random positions and rolls from the engine's `positions()` and `dice_rolls`); `match_walks()`, random valid command sequences through the decider from a new match, which yield reachable states and their events.

## Data Model

- **M001-VOCABULARY**: the closed sets, each a named `Literal` alias (Q011):

| Name | Values | Engine counterpart |
|---|---|---|
| `Side` | `white`, `black` | `Side` |
| `DieFace` | 1 to 6 | `DieFace` |
| `Phase` | `turn_start`, `awaiting_play`, `cube_offered`, `resign_offered`, `game_over`, `match_over` | `Phase` |
| `WinLevel` | `single`, `gammon`, `backgammon` | `WinLevel` |
| `CrawfordStatus` | `none`, `crawford`, `post_crawford` | `CrawfordStatus` |
| `UserKind` | `guest`, `registered`, `bot` | None (users are the server's) |
| `PresenceStatus` | `online`, `offline` | None |
| `Opponent` | `random`, `hot_seat` | None (BG-23 creates the seats) |
| `DoubleResponse` | `take`, `drop` | `TakeDouble`, `DropDouble` |
| `DecisionKind` | `turn`, `play`, `double`, `resignation`, `next_game` | the phases that await a seat (M008) |
| `CommandType` | `roll`, `submit_play`, `offer_double`, `respond_double`, `offer_resign`, `respond_resign`, `ready` | the commands a seat sends |
| `ErrorCode` | M009 | the engine's errors, and the server's |

- **M002-IDS-AND-COUNTS**: named, constrained aliases:
  - `CommandId`: a UUIDv7 (V004); schema `{"type": "string", "format": "uuid", "pattern": ...}`.
  - `TurnId`: an integer from 0; `PlayId` and `NodeId`: integers from 0, the engine's play and node ids.
  - `Identifier`: an opaque, URL-safe string of 1 to 64 characters (`^[A-Za-z0-9_-]+$`), for match ids, user ids and seat ids.
  - `PositionId`: GNU Backgammon's Position ID, 14 base64 characters whose last one leaves the padding bits at zero (`^[A-Za-z0-9+/]{13}[AQgw]$`).
  - `SlotCounts`: exactly 26 integers from 0, one side's checkers in its own pip numbers (0 borne off, 1 to 24 the points, 25 the bar).
- **M003-CLIENT-MESSAGES** (`ClientMessage`):

| `type` | Fields besides `type` | Engine command |
|---|---|---|
| `hello` | `protocol_version` (integer from 1), `last_seq` (integer from 0: the last `seq` applied, 0 for none) | None |
| `roll` | `cmd_id`, `turn_id` | `Roll` (the server draws the dice) |
| `submit_play` | `cmd_id`, `turn_id`, `play_id` | `SubmitPlay` |
| `offer_double` | `cmd_id`, `turn_id` | `OfferDouble` |
| `respond_double` | `cmd_id`, `turn_id`, `response` (`take` or `drop`) | `TakeDouble` or `DropDouble` |
| `offer_resign` | `cmd_id`, `turn_id`, `level` | `OfferResignation` |
| `respond_resign` | `cmd_id`, `turn_id`, `accept` (boolean) | `AcceptResignation` or `RejectResignation` |
| `ready` | `cmd_id`, `turn_id` | `StartGame` (the server rolls the opening) |

- **M004-SERVER-MESSAGES** (`ServerMessage`):

| `type` | Fields besides `type` | Sent |
|---|---|---|
| `snapshot` | `snapshot`: a `MatchSnapshot` | After `hello` when more than 200 events were missed, or on a resync |
| `event` | `seq` (from 1), `event`: a `MatchEvent`, `state`: the `MatchView` after it | To every connection of the match, after the commit |
| `ack` | `cmd_id`, `duplicate` (boolean) | To the sender of a command that was applied, or that had been applied already |
| `error` | `cmd_id` (or `null`), `code`, `message` (non-empty text) | To the sender of a refused command or an unreadable frame |
| `presence` | `white`, `black`: `online` or `offline` | To every connection, when a seat connects or disconnects |
| `decision_required` | `turn_id`, `side`, `kind`, `actions`, `graph` (or `null`), `deadline` (or `null`) | To the acting seat only |

- **M005-MATCH-VIEW**: the snapshot DTOs, field for field the engine's state (V009):
  - `SettingsView`: `length` (from 1, or `null` for money), `crawford`, `jacoby`, `max_cube` (from 1), `variant` (the variant's name).
  - `CheckerCounts`: `white`, `black`: `SlotCounts`.
  - `CubeView`: `value` (from 1), `owner` (a side, or `null` while centred). `ScoreView`: `white`, `black` (from 0).
  - `GameView`: `board` (`CheckerCounts`), `turn` (the side on turn: it rolls and plays, and while an offer is pending it is the side that made it), `cube`, `dice` (two faces as rolled, or `null`; the opening roll is White's die then Black's), `position_id` (GNU Backgammon's Position ID of `board` with `turn` on roll).
  - `MatchView`: `settings`, `phase`, `score`, `game_number` (from 0), `crawford`, `game` (or `null`), `resignation` (the level offered while one is pending, or `null`), `winner` (or `null`).
  - `UserView`: `id` (`Identifier`), `display_name` (1 to 64 characters), `kind`. `SeatsView`: `white`, `black`: `UserView`; one user holds both in hot-seat.
  - `MatchSnapshot`: `match_id` (`Identifier`), `seq` (from 1: the last event folded into `state`), `seats`, `state` (`MatchView`).
- **M006-EVENTS** (`MatchEvent`), one per engine event, its `type` the event's name in snake case:

| `type` | Fields besides `type` |
|---|---|
| `match_created` | `settings`, `white`, `black` (seat ids) |
| `game_started` | `number` (from 1), `score` (before the game), `crawford` |
| `opening_rolled` | `dice` (White's die, Black's die), `opener` (or `null` on a tie) |
| `dice_rolled` | `side`, `dice` |
| `play_made` | `side`, `moves` (the canonical play: up to four `CheckerMoveView`s) |
| `turn_passed`, `cube_offered`, `cube_taken`, `cube_dropped`, `resign_accepted`, `resign_rejected`, `match_forfeited` | `side` |
| `resign_offered` | `side`, `level` |
| `game_won` | `winner`, `level`, `points` (from 1) |
| `match_won` | `winner` |

- **M007-PLAY-GRAPH**, the shape of `play-graphs.json`:
  - `CheckerMoveView`: `from` (1 to 25), `to` (0 to 24), `die`, `hit`. `GraphEdgeView`: the same and `target` (`NodeId`).
  - `GraphNodeView`: `id`, `dice_left` (up to four faces, the higher first), `play_id` (a leaf's, or `null`), `edges`.
  - `PlayView`: `id` (`PlayId`), `moves` (up to four). `PlayGraphView`: `nodes` (at least one), `plays` (at least one).
  - Guaranteed by the engine, not re-checked by the model: node `i` is at index `i`, the root is node 0, the leaves come last in play order, every edge leads to a later node, and every path from the root ends in a leaf. A node's position is the game's board after the moves of any path to it.
- **M008-DECISIONS**:

| Phase | `kind` | `actions` (in this order) | `graph` |
|---|---|---|---|
| `TURN_START` | `turn` | `roll`, `offer_double` (when the cube may be turned), `offer_resign` | `null` |
| `AWAITING_PLAY` | `play` | `submit_play`, `offer_resign` | the roll's graph |
| `CUBE_OFFERED` | `double` | `respond_double` | `null` |
| `RESIGN_OFFERED` | `resignation` | `respond_resign` | `null` |
| `GAME_OVER` | `next_game` | `ready` | `null` |
| `MATCH_OVER` | None | None | None |

- **M009-ERROR-CODES** (`ErrorCode`):

| Code | Meaning | Where it comes from |
|---|---|---|
| `INVALID_MESSAGE` | The frame or body is not a valid message | `InvalidMessageError`; REST validation (422) |
| `UNSUPPORTED_PROTOCOL_VERSION` | `hello` names a version the server does not speak | The socket (BG-24) |
| `STALE_TURN` | The command's `turn_id` is not the current decision's | The application (BG-21) |
| `WRONG_PHASE` | The match's phase does not accept the command | `WrongPhaseError` |
| `WRONG_SIDE` | The sender may not act now | `WrongSideError` |
| `UNKNOWN_PLAY` | `play_id` names no leaf of the turn's graph | `UnknownPlayError` |
| `CUBE_UNAVAILABLE` | The cube may not be turned (Crawford, owner, maximum) | `CubeUnavailableError` and its three subclasses |
| `NOT_AUTHENTICATED` | No session (401) | REST and socket authentication (BG-23, BG-24) |
| `FORBIDDEN` | The principal may not act on this match (403) | Seat and role checks |
| `NOT_FOUND` | No such match (404) | Repositories |
| `INTERNAL_ERROR` | A failure the client cannot fix | Any other error, engine errors included |

- **M010-REST-BODIES**: `CreateMatchRequest`: `opponent` (`Opponent`), `format` (`MatchFormat`: `MatchToPoints` with `type: "match"` and `length` from 1 to 64, or `MoneySession` with `type: "money"` and `jacoby`). `HealthResponse`: `status: "ok"`. `ErrorResponse`: `code`, `message`. Proposed routes (BG-23 fixes them): `POST /api/v1/guest-sessions` → 201 `UserView`; `GET /api/v1/me` → `UserView`; `POST /api/v1/matches` (`CreateMatchRequest`) → 201 `MatchSnapshot`; `GET /api/v1/matches/{id}` → `MatchSnapshot`; `GET /api/v1/health` → `HealthResponse`; errors → `ErrorResponse`.
- **M011-FIXTURE-FORMAT**: `contracts/fixtures/protocol-messages.json` is one JSON object: `format` (`"backgammon-protocol-fixtures"`), `version` (1), `protocol_version` (1), `note`, and `fixtures`, each with `id` (kebab-case, unique), `description`, `schema` (`ClientMessage`, `ServerMessage`, `CreateMatchRequest`, `MatchSnapshot`, `UserView`, `HealthResponse` or `ErrorResponse`) and `value` (the JSON value). Readers validate `value` against the named schema.
- **Validation rules** (all models):
  - **V001-STRICT-TYPES**: no coercion: integers are JSON integers, booleans are JSON booleans, strings are JSON strings (E004).
  - **V002-CLOSED-MODELS**: an unknown field is refused (E005).
  - **V003-DISCRIMINATOR**: `type` is required and names a member of the union (E002, E003).
  - **V004-COMMAND-ID**: the text matches `^[0-9a-f]{8}-[0-9a-f]{4}-7[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`, and the parsed `uuid.UUID` has `version == 7` and `variant == uuid.RFC_4122` (E006).
  - **V005-RANGES**: the bounds of M002 to M010: counts and scores from 0, seq from 1 (`last_seq` from 0), versions, game numbers and points from 1, points 1 to 25 and 0 to 24 for moves, at most four moves and dice left, a match length of 1 to 64.
  - **V006-GRAPH-WITH-PLAY**: `decision_required` carries a graph exactly when its kind is `play`.
  - **V007-ACTIONS**: `actions` holds no duplicate, only command types its kind allows, and always the kind's own (M008).
  - **V008-AWARE-DEADLINE**: a deadline is an ISO 8601 date and time with an offset (E018).
  - **V009-COUNTS**: every `SlotCounts` has 26 values from 0.
  - **V010-IDENTIFIERS**: ids match `^[A-Za-z0-9_-]+$`, 1 to 64 characters.
- **Immutability.** Every model is frozen with tuple fields; the mappers return new values. **Follows:** PY300, PY319. **Avoids:** PZ206, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-PACKAGE**: the distribution's version is `__version__`; `py.typed` ships; the declared dependencies are exactly the engine and Pydantic; the package exports exactly its modules' `__all__` (F001, S001).
- **U002-MODELS-ARE-CLOSED-VALUES**: every exported model has the base's strict, frozen, closed configuration (parametrised over all models), and a model built on the base is frozen, hashable, closed, strict and written with its wire names (F002, V002).
- **U003-VOCABULARY-MATCHES-ENGINE**: the literal sets equal the engine's enum values (`Side`, `Phase`, `WinLevel`, `CrawfordStatus`, the die faces), and every engine command a seat sends has a `CommandType` (F003, Q011).
- **U004-COMMAND-ID**: a UUIDv7 parses and serialises canonically; each form of E006 is refused with its message; a `uuid.UUID` of another version is refused in Python mode too (F004, V004).
- **U005-CLIENT-MESSAGES**: each client message type parses from a hand-written frame and serialises back to the same JSON (parametrised) (F005, S002).
- **U006-SERVER-MESSAGES**: the same for each server message type (F006, S003).
- **U007-DISCRIMINATOR-ERRORS**: invalid JSON, a JSON array, a missing `type`, an unknown `type`, a numeric `type` and a server type sent to the server are refused with `InvalidMessageError` and a message that lists the expected tags (E001 to E003, V003).
- **U008-STRICTNESS**: the coercions of E004 and an extra field are refused; a naive deadline is refused (V001, V002, V008).
- **U009-PARSE-ERROR-COMMAND-ID**: an invalid command keeps its readable `cmd_id`; an unreadable or invalid `cmd_id` gives `None` (F012, L002, E019).
- **U010-DECISION-RULES**: a `play` decision without a graph, another kind with one, an action of another kind, a duplicate action and a missing main action are refused (V006, V007).
- **U011-HELLO**: any version from 1 parses; 0 and a negative `last_seq` are refused (E017, F016).
- **U012-REST-BODIES**: both formats of `CreateMatchRequest` parse; a length of 0 or 65, a Jacoby flag in a match format and an unknown opponent are refused; the other bodies round-trip (F011).
- **U013-MATCH-VIEW**: `match_view` of a new match (no game), of a match awaiting White's opening play, of a doubled cube owned by Black, of a resignation offered after rolling, of a money session with the Jacoby rule, of a Crawford game, of a finished match; each field equals the engine's (F007, F013, E009, E010, E015).
- **U014-EVENTS**: `match_event` of one event of every class, each with its expected DTO written by hand; the opening tie (E016) (F008, L004).
- **U015-PLAY-GRAPH-VIEW**: ADR-003's 6-1 graph maps node for node and edge for edge; a no-move roll gives one root leaf; a double maps with its dice left (F009, E007, E008).
- **U016-DECISIONS**: `decision_message` in every phase for the side that acts, with the actions of M008; the cube cases of E011 and E012 (Crawford, owned by the opponent, at the maximum); a play's graph is the roll's; a resignation offered after rolling and rejected gives the play back; `NoDecisionError` for the other side and for a finished match (F014, E011 to E014).
- **U017-ERROR-CODES**: `error_code` of each engine error class of M009, the cube's three subclasses included, and of an unrelated engine error (F015).
- **U018-SNAPSHOT-AND-EVENT-MESSAGES**: `event_message` and `match_snapshot` wrap the mapped values with their `seq` (A007, A008).
- **U019-SCHEMA-EXPORT**: the export holds the three unions with their discriminator mappings, every REST body and every named type; references follow the template, OpenAPI's included; `$defs` keys are sorted; the document is valid JSON ending with one newline (F017).

**Property Test Scenarios** (Hypothesis)

- **U020-PROP-CLIENT-ROUND-TRIP**: any generated client message serialises, parses back equal, and serialises again to the same text (S008).
- **U021-PROP-SERVER-ROUND-TRIP**: the same for any generated server message, graphs of random positions included (S008).
- **U022-PROP-GRAPH-MAPPING**: for any position and roll, `play_graph_view` keeps every node, dice left, play id, edge and play of the engine's graph, in order, and validates and round-trips (S004).
- **U023-PROP-WALKS**: along random match walks, every event maps and round-trips, every state's view round-trips, and for both sides `decision_message` either raises `NoDecisionError` exactly when the decider accepts no client command from that side, or lists exactly the accepted commands' types and carries a graph exactly in `AWAITING_PLAY` (S004, F014).

**Integration Test Scenarios**

- **I001-FIXTURES-VALIDATE**: every fixture's value validates against its schema and serialises back to the same data (S006).
- **I002-FIXTURES-COVER-THE-PROTOCOL**: the fixtures hold every client and server message type, every event type, every decision kind, a snapshot, a graph and every REST body (S006).
- **I003-FIXTURES-DRIFT**: the committed file is what `protocol_fixtures.py` writes now; the rendered text reads back as the same data (S006, N004).
- **I004-PLAY-GRAPH-FIXTURES**: each of the ten graphs of `play-graphs.json` validates as a `PlayGraphView` and equals `play_graph_view` of its golden's graph (F020).
- **I005-SCHEMA-BYTE-STABLE**: `export_json_schema()` gives the same text twice in one process, and in two fresh processes with different hash seeds (S005, N004).
- **I006-BACKEND-GATES**: `make test-backend` passes (protocol at 100% line and branch); `make test-properties` passes; the CI backend job is timed before and after (S008, N007).
- **I007-FULL-CHECK**: `make check`, `make docs`, `uv run lint-imports`, `uv run pre-commit run --files <changed files>` pass (S010).

**Test Data Requirements**

- **T001-HAND-WRITTEN-FRAMES**: one minimal JSON frame per message type, written by hand in the tests, independent of the mappers.
- **T002-ENGINE-SCENARIOS**: states and events driven through the decider: `match_builders` (`create`, `run`, `submit`, `opened`, `black_to_roll`, `phase_states`, `row_scenarios`, `game_on`), BG-10's golden positions.
- **T003-STRATEGIES**: `protocol_strategies.py` (L006), on top of the engine's `strategies.py`.
- **T004-PROTOCOL-FIXTURES**: `contracts/fixtures/protocol-messages.json` (M011).

## Risk Assessment

- **R001-STRICT-READERS-AND-EVOLUTION**: closed models mean that any change to a server message, an added optional field included, breaks readers built on these models or on the generated Zod schemas. Impact medium (external bots from M3), probability medium. Mitigation: the compatibility policy of Q003 states it; `protocol_version` is bumped for every such change; the frontend and server ship together; BG-25's drift check makes every change visible.
- **R002-FASTAPI-PYTHON-MODE**: FastAPI validates request bodies in Python mode, where strict models refuse arrays for tuples and strings for UUIDs and datetimes. Impact medium (BG-23), probability low today: the REST request body of the slice (`CreateMatchRequest`) holds only strings, integers, booleans and a nested model, which strict Python mode accepts. Mitigation: documented for BG-23; a request body that needs such a field is validated with `validate_json` by the route.
- **R003-GRAPH-SIZE**: a double's graph reaches hundreds of KB (N008). Impact low (one frame; uvicorn accepts 16 MB, browsers have no limit, the `websockets` client's default is 1 MiB), probability low. Mitigation: measured; nodes carry no positions (Q007); BG-24 may compress frames (`permessage-deflate`) if needed.
- **R004-STATE-IN-EVERY-EVENT**: each `event` message repeats the match view (about 450 bytes). Impact low (a replay of 200 events is about 108 KB), probability certain. Mitigation: the reconnect threshold (ADR-005) bounds replays; the gain is that clients hold no `evolve` (Q006).
- **R005-PARALLEL-MERGE**: BG-20 edits the same shared files and also changes `uv.lock`. Impact low, probability high. Mitigation: additive edits only, listed in the plan's log; after the rebase, `uv lock` and `make check` settle `uv.lock`.
- **R006-NAME-CLASHES**: the wire's `Side`, `Phase` and `WinLevel` are `Literal` types with the engine's names. Impact low (confusion in `api/`), probability medium. Mitigation: the mappers import the engine as a module (`import backgammon_engine as engine`); the docs say which is which.
- **R007-PROBING-THE-DECIDER**: L001 asks the decider about plausible commands; a future command with arguments the probe does not supply would be missed. Impact low, probability low. Mitigation: a test fails when the transition table gains a command class the probe does not know (U003, U016).

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that BG-21 to BG-28 can rely on them.

### Q001-PACKAGE-AND-MODULES
**Question:** How is the package laid out, and what does it depend on?

**Decision:** `backend/protocol` (distribution `backgammon-protocol`, package `backgammon_protocol`), laid out like the engine. Runtime dependencies: `backgammon-engine` (workspace source) and `pydantic>=2.14`. Modules: `base` (`WireModel`), `vocabulary`, `snapshot`, `graph`, `events`, `messages` (with parsing), `rest`, `mappers`, `schema`, `errors`; each defines `__all__`, and the package re-exports them all with `__version__`.

**Rationale:** one module per kind of wire value keeps each small and cohesive (Y100, Y107), and the flat layout follows Y109. `>=2.14` is the line that was locked and tested, and its configuration keys (`serialize_by_alias`, `use_attribute_docstrings`) exist there.

**Impact:** U001; `deptry` sees exactly two runtime imports.

### Q002-STRICT-FROZEN-CLOSED-MODELS
**Question:** How strict are the models?

**Decision:** `WireModel` sets `strict=True`, `frozen=True`, `extra="forbid"`, `serialize_by_alias=True` and `use_attribute_docstrings=True`. Wire data is validated with `validate_json` (the parse functions, `model_validate_json`). `type` fields have no default, so the schema lists them as required.

**Rationale:** a contract that both sides check should accept exactly what its schema says: no `"17"` for an integer, no misspelt field quietly ignored. JSON-mode strictness still reads arrays into tuples and text into UUIDs and datetimes, which Python-mode strictness refuses (R002). Frozen models with tuple fields are hashable values (PY300). A default on `type` would make the discriminator optional in the schema, and so in the generated Zod types.

**Impact:** U002, U008; documented on the overview page; BG-23's note in R002.

### Q003-COMPATIBILITY-AND-PROTOCOL-VERSION
**Question:** What counts as a breaking change, and how is the version checked?

**Decision:** `PROTOCOL_VERSION = 1`. Because every model is closed (Q002), any change to a server-to-client message (a field added, even optional; a new message type; a new value in a closed set; a field removed or renamed) breaks older readers and bumps the version. A client-to-server change is compatible only when it adds an optional field or a new message type, which older clients simply never send; anything else bumps the version. `hello` keeps its shape in every version: the server reads the version and refuses one it does not speak with `UNSUPPORTED_PROTOCOL_VERSION` (BG-24 fixes what follows the refusal). A server speaks one version.

**Rationale:** the contracts rules require a bump for any breaking change and optional new fields; closed readers make "optional" protect only the client-to-server direction, and the policy says so plainly instead of promising tolerance the readers do not have. A stable `hello` is what makes the refusal possible.

**Impact:** U011; the overview page; R001.

### Q004-COMMAND-IDS
**Question:** How are `cmd_id`s typed and checked, given that Python 3.13 has no `uuid.uuid7()`?

**Decision:** `CommandId` is a `uuid.UUID` in its canonical text form: 36 characters, lower-case hexadecimal, hyphens, version digit 7 and variant digit 8, 9, a or b (V004). A before-validator checks the text, and an after-validator checks the parsed value with the standard library (`value.version == 7 and value.variant == uuid.RFC_4122`), so a `UUID` built in Python is checked too. The server never generates command ids, so nothing generates them here; the tests build UUIDv7 values by setting the version and variant bits of random 128-bit integers.

**Rationale:** clients create the id before the first send (ADR-005), and the server answers with the same id in `ack` and `error`: one spelling per id means a client can match the answer by string equality, and the pattern makes the generated Zod schema check exactly what the server checks. Pydantic's UUID parser also accepts upper case, no hyphens, braces and `urn:uuid:` (all five forms were tried), hence the text check. No UUID library is needed to validate.

**Impact:** U004, U020; the overview page explains how clients create UUIDv7s.

### Q005-TURN-IDS-AND-SEQUENCE-NUMBERS
**Question:** What are `turn_id` and `seq` on the wire?

**Decision:** `seq` is an event's position in the match log, from 1 (`match_created` is 1); a snapshot's `seq` is the last event folded into it; `hello.last_seq` is the last `seq` the client applied, 0 for none. `turn_id` is an integer from 0 that names a decision; commands echo the `turn_id` of the decision they answer. The application chooses it (BG-21, BG-22); the recommended convention, which the fixtures and docs follow, is the `seq` of the last event when the decision was issued, as the match-flow page suggests: every committed command appends an event, so the number changes with every decision and never repeats.

**Rationale:** the wire needs a total order (`seq`) and a decision name (`turn_id`); how the server numbers decisions is an application concern, but one convention, stated once, saves BG-21 and BG-26 a guess.

**Impact:** U011, the fixtures, the handshake page; a note for BG-21.

### Q006-EVENTS-CARRY-THE-STATE
**Question:** Does a client rebuild the match from the events, or does the server send the state?

**Decision:** an `event` message carries the event (what happened, for animation, sound and the move list) and `state`, the match view after it. A client applies events in `seq` order by replacing its view with each `state`; it never folds events itself.

**Rationale:** folding events in TypeScript would re-implement the engine's `evolve` (board updates, the cube, scores, the Crawford status, which phase a rejected resignation returns to), the kind of second copy ADR-003 rules out. BG-28 requires that the animation queue never shows a state the server did not send, which this makes true by construction. The cost is about 450 bytes per event (R004).

**Impact:** U018, U023; BG-26's `GameSession` stores the latest `state`; BG-28 animates from the previous state to the next with the event's moves.

### Q007-THE-GRAPH-DTO
**Question:** What does the graph in `decision_required` hold? Does each node carry its position?

**Decision:** the graph adopts BG-10's fixture shape unchanged (M007), so the ten graphs of `play-graphs.json` are protocol graphs, and a test keeps them equal to the mapper's output. Nodes carry no position: a node's position is the game's board (in the view the client already holds) after the moves of any path to it, and the client draws it by applying each edge's move as it walks (one checker from `from` to `to`; with `hit`, the opposing checker on that point to its bar). The graph's moves are in the acting side's numbering, which `decision_required.side` names.

**Rationale:** the engine's `GraphNode` does not store positions either. Full positions would add 125 bytes per node: +70% at the median graph and +37% (to 552 KB) at the largest of 28,529 measured. A Position ID per node would need a decoder in TypeScript. Applying a move the server describes is not a rule (legality, hits and bearing off are decided by the server) and the client needs it anyway to animate `play_made` (BG-28). `plays` stays, as ADR-003 promises the numbered list to bots and language models.

**Impact:** U015, U022, I004; `contracts/README.md` and the legal-move graph page say the protocol adopted the shape.

### Q008-DECISION-KINDS-AND-ACTIONS
**Question:** What does `decision_required` tell the acting seat, and where does it come from?

**Decision:** besides `turn_id`, `kind`, `graph` and `deadline` (ADR-005), it names the `side` that must act (both sides are one client in hot-seat) and lists `actions`, the command types that side may send now (M008). `decision_message(state, side, ...)` builds it from the engine: the kind from the phase, the actions by asking the decider about a plausible command of each kind (L001), the graph with `play_graph`. The model refuses a play without a graph, a graph elsewhere, duplicate actions, actions of another kind and a missing main action (V006, V007).

**Rationale:** whether a side may double depends on the Crawford game, the cube's owner and the maximum: rules, which the frontend must not hold. Asking the decider keeps one source for them. Listing every action, rather than a `can_double` flag, lets the action bar show exactly what the server accepts without knowing which kinds allow resigning.

**Impact:** U010, U016, U023; BG-22 picks the acting side and calls the mapper through `api/`.

### Q009-ERROR-CODES
**Question:** Which error codes exist, and who maps engine errors?

**Decision:** the closed set of M009, shared by the socket's `error` and REST's `ErrorResponse`. `error_code(error)` maps the engine's errors by class, most specific first, and anything else to `INTERNAL_ERROR`; the application's own errors (stale turn, missing seat) are mapped by `api/`, which knows them.

**Rationale:** one set gives BG-26 one table of user-facing messages; mapping the engine's errors here keeps the engine-to-wire vocabulary in one package (Z200), while the application's errors cannot be known here (ADR-002).

**Impact:** U017; the message reference lists the codes.

### Q010-THE-SNAPSHOT
**Question:** What does a snapshot hold?

**Decision:** `MatchSnapshot` is `match_id`, `seq`, `seats` (a `UserView` per side) and `state`, the `MatchView`. The view mirrors the engine's `MatchState` field for field, and the game view adds `position_id`, GNU Backgammon's Position ID of the board with the side on turn on roll. The Match ID is not on the wire.

**Rationale:** the same DTO answers `GET /api/v1/matches/{id}` and the socket's `snapshot`, so a client renders both the same way; seats come from the server (the engine's state keeps no seat ids). The Position ID costs 14 characters and serves export and bug reports (FR-111); the Match ID could not be encoded for every state the engine holds and would clash with the server's `match_id`.

**Impact:** U013, U018; M005.

### Q011-WIRE-VOCABULARY
**Question:** Do the DTOs reuse the engine's enums, or define their own?

**Decision:** their own: named `Literal` aliases (M001) whose values are the engine's enum values, translated by explicit tables in the mappers, which tests check against every engine member.

**Rationale:** ADR-006 keeps engine internals off the wire (Z200): renaming an engine member must fail a test, not silently change the contract. `Literal`s give string unions in TypeScript (no enums, TY109) and named schema definitions.

**Impact:** U003; R006.

### Q012-FROM-AND-TO
**Question:** `from` is a Python keyword. How do the move DTOs spell it?

**Decision:** the fields are `from_point` and `to_point`, with the aliases `from` and `to`; models validate by alias only and serialise by alias. The mappers build them with `model_validate` and the alias keys.

**Rationale:** the wire keeps BG-10's shape (Q007); validating by alias only keeps one spelling on the wire (Pydantic's `validate_by_name` would also accept `from_point`).

**Impact:** U015, I004.

### Q013-REST-BODIES
**Question:** Which REST bodies does the slice need, and in what shape?

**Decision:** M010. The match format is a discriminated union (`{"type": "match", "length": 5}` or `{"type": "money", "jacoby": true}`), so no request can mix a length and the Jacoby rule; a match uses the Crawford rule (PRD FR-105), so the request has no Crawford flag. Lengths run from 1 to 64, the default maximum cube, beyond which the cube can no longer decide a match.

**Rationale:** BG-23 needs bodies from this package; a union makes invalid combinations unrepresentable. BG-23 fixes routes and status codes and may add bodies.

**Impact:** U012; the message reference lists the bodies.

### Q014-SCHEMA-EXPORT
**Question:** What does the export hold, and how is it kept deterministic?

**Decision:** `json_schemas(ref_template=...)` returns every definition by name (L003): the unions `ClientMessage`, `ServerMessage` and `MatchEvent`, the REST bodies, and every model and named type they reference; BG-25 passes `"#/components/schemas/{model}"` and merges the result into the OpenAPI document. Schemas are generated in validation mode (they are identical to serialisation mode for these models). `export_json_schema()` returns a JSON Schema (draft 2020-12) document with sorted keys, two-space indents and a final newline. No schema file is committed here: `contracts/openapi.json` (BG-25) is the committed contract.

**Rationale:** sorting the keys makes the text independent of dictionary order; lists keep Pydantic's order (fields, enum values, union members), which is fixed by the code. Committing a second schema file would give the contract two sources.

**Impact:** U019, I005.

### Q015-PROTOCOL-FIXTURES
**Question:** How are the golden protocol fixtures made and checked?

**Decision:** one file, `contracts/fixtures/protocol-messages.json` (M011), generated by `protocol_fixtures.py` from engine scenarios through the mappers (L005), rendered by BG-10's renderer, marked `linguist-generated`, never edited by hand; a test compares it with what the generator writes now. Each fixture names the schema it validates against. The values are checked by reading them (the plan's log records the review) and by the mapper tests, which compare against hand-written expectations.

**Rationale:** messages built by hand would be long (an `event` repeats the match view) and easy to get subtly wrong; generating them from real engine states makes every example one the server can send, and the drift test makes every change to the wire visible in review. Naming the schema lets Vitest (BG-25) validate each value with the matching generated Zod schema.

**Impact:** I001 to I003; `contracts/README.md`.

### Q016-PRESENCE
**Question:** What does `presence` carry?

**Decision:** the whole presence of both seats: `white` and `black`, each `online` or `offline`, sent whenever either changes and after `hello`.

**Rationale:** a full state cannot be misapplied the way a delta can, and presence is not in the log, so a reconnecting client needs the current value rather than a history. A bot seat is online while its agent runs.

**Impact:** U006; the message reference.

### Q017-RESPONDING-TO-A-DOUBLE
**Question:** `respond_resign` has `accept` (a boolean). Should `respond_double` have a boolean too?

**Decision:** no: `response`, `"take"` or `"drop"` (`DoubleResponse`).

**Rationale:** ADR-005 names the two answers; a closed set reads better than a boolean flag (PY107, Z205) and leaves room for a beaver (ADR-004) without a new field. `accept` keeps the name ADR-005 gives it.

**Impact:** U005.

### Q018-PARSE-ERRORS
**Question:** What do the parse functions raise?

**Decision:** `InvalidMessageError`, a `ProtocolError` and a `ValueError`, raised from Pydantic's `ValidationError`, with a message that names the union and the first problems, and `cmd_id` when the frame has a readable one (L002).

**Rationale:** BG-24 must answer every command with an `ack` or an `error` carrying its `cmd_id` (BG-24 AC), including commands that fail validation; reading the id leniently lets it. Wrapping keeps Pydantic's error type out of `api/`'s control flow.

**Impact:** U007, U009.

### Q019-IMPORT-CONTRACTS
**Question:** Which import contracts can be added now?

**Decision:** "The engine never imports the protocol" (forbidden: `backgammon_engine` → `backgammon_protocol`) and "The protocol stays a thin contract over the engine" (forbidden: `backgammon_protocol` → `anthropic`, `fastapi`, `httpx`, `numpy`, `sqlalchemy`, `starlette`, `backgammon_ai`, `backgammon_server`, `backgammon_training`, `backgammon_bot`, `backgammon_mcp`; import-linter accepts modules that do not exist yet). BG-21 adds "the application never imports the protocol" (`backgammon_server.application` → `backgammon_protocol`), which needs the server package to exist.

**Rationale:** these are the boundaries of ADR-002 that hold today.

**Impact:** S001; `uv run lint-imports`.

### Q020-SHARED-FILES-AND-TEST-PATHS
**Question:** How do the protocol's tests reach their helpers and the engine's, and how are the shared files touched?

**Decision:** pytest's `pythonpath` gains `backend/protocol/tests`, and mypy's `mypy_path` gains `backend/engine/tests` (the protocol's tests import `match_builders`, `strategies` and `graph_fixtures`); the protocol's helper modules are named `protocol_strategies.py` and `protocol_fixtures.py`. Every shared-file edit is additive: an item appended to a list, or a new block after the existing ones. The Hypothesis profiles stay in `backend/conftest.py`.

**Rationale:** BG-20 edits the same files in parallel; additive edits keep the rebase mechanical, and prefixed names keep two tests folders on one path from shadowing each other.

**Impact:** F022; the plan's log lists every edit.

### Q021-DOCS
**Question:** Where is the protocol documented?

**Decision:** a new chapter, `.knowledge/02-protocol/` ("Wire protocol"): `01-overview.md` (the package, the unions, strictness and compatibility, ids, the client's duties, the mappers, the schema export, the fixtures, how it is tested), `02-handshake-and-reconnect.md` (connecting, `hello`, replay or snapshot, the pending decision, acks, duplicates, `STALE_TURN`, gaps), `03-message-reference.md` (every message, event, DTO, decision kind, error code and REST body, with examples). `docs/conf.py` mirrors it, `docs/index.md` lists it, `.knowledge/index.md` describes it. BG-24 adds close codes and server behaviour to the handshake page.

**Rationale:** the DoD asks for the WebSocket protocol page and a message reference; one topic per page (AGENTS.md).

**Impact:** S009; `make docs`.
