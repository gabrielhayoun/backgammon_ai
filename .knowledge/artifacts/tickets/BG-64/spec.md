# Spec: Position analysis: the network's probabilities for replays and commentary

**File:** `.knowledge/artifacts/tickets/BG-64/spec.md`
**Task ID:** BG-64
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented, uncommitted

---

## Overview

- **Summary.** Give the server one way to ask the committed champion what it thinks of a position (FR-207, FR-315), for two readers:
  - **the replay**: every frame of `GET /api/v1/matches/{match_id}/replay` carries an optional `analysis`, the chances of the position it shows (BG-44 Q006; the chart of BG-70);
  - **the commentary** of the network bots (BG-66): `analyse_state` gives the numbers a template needs, through the same port.
- **Problem.** `backgammon_ai.td` can value a batch of positions (`TDEvaluator.probabilities`), but nothing on the server calls it, and the wire has no place for the result.
- **Goals.** One port in the application layer (`PositionAnalyser`) and one adapter over `backgammon_ai.td`, loaded once at start-up; a replay page analysed in one batch, in well under the time a request costs anyway; the champion's absence or failure costs a replay nothing but its analysis. No new package, no new dependency, no change to `backgammon_ai`.

## Success Criteria

- **S001-PORT**: `PositionAnalyser.analyse(positions)` takes a batch of `AnalysisPosition` values (a board and the side on roll) and returns one `PositionAnalysis` each, cubeless and from both sides' points of view, or `None` when it cannot (AC 1).
- **S002-ADAPTER**: `TDPositionAnalyser` implements it over `TDEvaluator` on the champion, which `champion_analyser()` loads once, at start-up; it runs the batch in a worker thread and, on a failing model, logs and answers `None` (AC 1, 2).
- **S003-REPLAY-FIELD**: `ReplayFrame` gains the nullable `analysis` (Q002); frames follow the rules of Q003: the ending of a game carries the exact result, a frame that changes nothing on the board carries the analysis of the position it follows (AC 3).
- **S004-CONSISTENT**: every chance lies in [0, 1]; a win is at least a gammon and a gammon at least a backgammon; the two sides' wins sum to one; the equities are opposite: a property over generated positions, and a test of the exact results (AC 4).
- **S005-NO-CHAMPION**: with no champion, or a failing one, the replay answers as before, every `analysis` `null`; the server starts, and says so in its log (AC 2).
- **S006-COMMENTARY**: `analyse_state(analyser, state)` analyses the position of a match state through the port, with no second path to the network (AC 6).
- **S007-BATCH**: a replay page is analysed in one call of the port, each distinct position once; a 400-frame replay is analysed in the time Q005 records (AC 2, brief).
- **S008-CONTRACT**: `contracts/openapi.json`, the generated client and the golden fixtures are regenerated; the existing viewer's tests pass unchanged (AC 7).
- **S009-IMAGE**: the server's image carries the champion (Q010).
- **S010-QUALITY**: `make check`, `make docs` and `pre-commit` pass; the backend's coverage stays at 100% for the new code; the REST page, the message reference, the network page and `architecture.md` follow.

## Requirements Analysis

**Functional Requirements**

- **F001-VALUES** (`application/chances.py`): `AnalysisPosition(board, on_roll)`, `SideChances(win, gammon, backgammon, equity)`, `PositionAnalysis(white, black)` with `of(side)` and `decided(winner, level)`.
- **F002-PORT** (`application/ports.py`): the `PositionAnalyser` protocol, one async method (PZ113).
- **F003-USE** (`application/analysis.py`): `position_to_analyse(state)`, `analyse_state(analyser, state)` and `analyse_frames(analyser, log, frames)`; `GetMatchReplay` takes an optional analyser and returns the page's analyses by `seq` in `MatchReplay.analysis`.
- **F004-ADAPTER** (`infrastructure/analysis.py`): `TDPositionAnalyser` and `champion_analyser(folder=None)`.
- **F005-WIRE** (`backgammon_protocol/analysis.py`, `history.py`, `mappers.py`): `SideChances`, `PositionAnalysis`, `ReplayFrame.analysis` (always written, `null` when absent), and `replay_frame(..., analysis=None)`.
- **F006-DELIVERY** (`api/views.py`, `api/history.py`): `analysis_view`, and `replay_view` writes each frame's analysis; the route's description says what the field is.
- **F007-WIRING** (`main.py`): `build_application(analyser=...)` builds the champion's by default, passes it to `GetMatchReplay` and keeps it in `Application.analyser` for BG-66.

**Non-Functional Requirements**

- **N001-LAYERS**: the application imports no network and no protocol; `infrastructure/analysis.py` imports `backgammon_ai.td` and the application; only the composition root imports it (import-linter, ADR-002).
- **N002-NEVER-AN-ERROR**: an analysis problem is never a response code: the replay is the log's fold first, the analysis a bonus.
- **N003-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings; fakes, not mocks (Z303).

**Dependencies**

- **D001-BG-53-BG-55**: `TDEvaluator.probabilities`, `Probabilities.flipped()`, `champion_evaluator()` and the committed champion.
- **D002-BG-44**: `GetMatchReplay`, `fold_events`, `ReplayFrame` and the replay route.
- **D003-DOWNSTREAM**: BG-66 reads `Application.analyser` and `analyse_state`; BG-70 reads `ReplayFrame.analysis`; BG-69 shows what BG-66 stores.

**Edge Cases**

- **E001-NO-GAME-ON-THE-BOARD**: `match_created`, `game_started` and a tied opening roll have no board: `analysis` is `null`.
- **E002-GAME-ENDINGS**: a play that bears off the last checker, a dropped double and an accepted resignation end a game in two events (the cause, then `game_won`): the cause, `game_won` and a following `match_won` all carry the result (Q003).
- **E003-FORFEIT**: a forfeited match ends with no game result: its frame is `null` (Q003).
- **E004-REPEATED-POSITIONS**: a roll, a cube offer and its answer, a resignation offer and its answer leave the board and the side on roll as they were, so they repeat the position they follow, evaluated once (Q007).
- **E005-MATCH-IN-PROGRESS**: a page of a match in progress is analysed like any other; its last frame is simply the newest (Q006).
- **E006-ALL-FRAMES-NULL**: a page whose analysis is unavailable has `null` everywhere; a client cannot tell it from a replay of games the network could not value, and need not.

**Out of Scope**

- The chart (BG-70) and the commentary text (BG-66); the cube decision (BG-58); changing `backgammon_ai`; any change to `.github/`.

## Technical Approach

- **The network's answer is for the side on roll before the roll.** The TD network values the position of the board with a side about to roll (ADR-013, `Position(on_roll, opponent)`). A frame's position is its game's board with the side on turn on roll: after a play the turn has already passed to the opponent (`PlayMade` evolves to the opponent's `TURN_START`), so the frame after a play shows the position the next roll starts from. Frames in `AWAITING_PLAY` repeat the pre-roll value of the position they follow: the dice are not an input of the network.
- **Both sides, one source.** The adapter gets the chances for the side on roll and flips them (`Probabilities.flipped()`) for the other, so the two views are one evaluation and cannot disagree beyond rounding.
- **The application decides which frames are analysed; the adapter only values positions.** The exact results of finished games never go near the network.
- **Test first (Y415).** The application tests use an in-memory fake of the port that counts its calls; the adapter's tests use the real champion.

### Related ADRs

- `ADR-002`: layers; `ADR-003`: the client computes nothing (the chart plots numbers the server sends); `ADR-013`: the network's outputs and the clamp. No new ADR: nothing cross-cutting changed.

### Code Quality Considerations

- PY102 (the port is a `Protocol`), PY301 and PY319 (frozen, slotted values), PY612 (`asyncio.to_thread` for the blocking work), PY604, PY611, Y103, Y104, Y414 (a property over generated positions), Z304, Z305.

## Detailed Component Design

- **C001-VALUES**: `SideChances` is one side's win, gammon-or-better, backgammon and cubeless equity; `PositionAnalysis(white, black)`; `PositionAnalysis.decided(winner, level)` is the result of a finished game: the winner `(1, 1 if gammon or better else 0, 1 if backgammon else 0, +points)`, the loser `(0, 0, 0, -points)`, points 1, 2 or 3.
- **C002-PORT**: `async def analyse(self, positions: Sequence[AnalysisPosition]) -> Sequence[PositionAnalysis] | None`: as many analyses as positions, in order; `None` when the model cannot answer; an empty batch is not asked.
- **C003-ADAPTER**: `TDPositionAnalyser(evaluator)`. `analyse` runs `_analyse` in `asyncio.to_thread`: it makes `backgammon_ai.search.Position(board.counts(side), board.counts(side.opponent))` for each position, calls `evaluator.probabilities` once, and for each result builds White's and Black's `SideChances` from the probabilities and their `flipped()`. Any exception from that is logged with its traceback and answered as `None` (the boundary of a numerical library: nothing it raises may reach a client). `champion_analyser(folder=None)` returns `TDPositionAnalyser(champion_evaluator(folder))`, or `None`, with a warning, when the champion cannot be loaded (`ModelFileError`).
- **C004-POSITION-OF-A-STATE**: `position_to_analyse(state)` is `AnalysisPosition(game.board, game.turn)` for a state with a game, unless the phase is `GAME_OVER` or `MATCH_OVER`; otherwise `None`.
- **C005-FRAMES**: `analyse_frames(analyser, log, frames)` returns `{seq: PositionAnalysis}` for the page's `frames`: the exact results of the finished games, read from the `GameWon` events of the whole `log` (the event, the one before it, and a `MatchWon` after it), and the other frames' positions, deduplicated and sent to the analyser in one call (not at all when there is none to send). It is all or nothing (Q008): no analyser, or an analyser that answers `None`, gives an empty mapping.
- **C006-USE-CASE**: `GetMatchReplay(unit_of_work, analyser=None)` folds the log as before, picks the page, and asks `analyse_frames` for the page's frames after the unit of work is closed; `MatchReplay.analysis` holds the result.
- **C007-WIRE**: `SideChances` (win, gammon, backgammon in [0, 1]; equity in [-3, 3]) and `PositionAnalysis(white, black)`; `ReplayFrame.analysis: PositionAnalysis | None`, with no default; `replay_frame(seq, event, state, analysis=None)`.
- **C008-FIXTURES**: the replay fixture's frames carry `analysis: null`; a new fixture, `match-replay-analysed`, shows frames 11 to 15 of Alice's replay (Q011).

## Testing Strategy

- **U001-VALUES** (`test_position_analysis.py`): `decided` for each level and side; `of`; `position_to_analyse` for every phase; the property of the exact results.
- **U002-FRAMES** (same file, fake analyser): the frames of a played match: no game, in-game, ending and match-won frames get what Q003 says; a roll repeats the position before it; the batch holds each distinct position once, in one call; an analyser that answers `None`, and no analyser, give an empty mapping; the analyser is not called when no frame needs it.
- **U003-USE-CASE** (`test_get_match_replay.py`): the page's frames carry the analyses by `seq`; a later page is analysed alone; the frames themselves are unchanged with and without the analyser.
- **U004-ADAPTER** (`test_td_position_analyser.py`, real champion): a won position (14 checkers off, one on the 1 point, the opponent not moved) shows a win of about 1 and a lost one about 0; the two sides' views sum to one and their equities are opposite; White on roll and the mirrored position with Black on roll agree exactly; the chances are the evaluator's, flipped for the other side; a batch gives each position the same chances as alone, up to BLAS's rounding; a failing evaluator answers `None` and logs; a missing folder gives no analyser and a warning; an empty batch is answered without the network; a page of 500 positions is analysed inside 0.5 s.
- **U005-CONSISTENCY** (Hypothesis): over positions reached by random play from the start, each analysis holds S004.
- **U006-API** (`test_api_history.py`, `test_api_views.py`): a finished match's replay over REST carries analyses that validate as `wire.MatchReplay`, the last frame exact; with an analyser that cannot answer the same replay has `null` everywhere and the status is 200; the view maps each `seq`'s analysis.
- **U007-COMPOSITION** (`test_composition_root.py`): `build_application()` has the champion's analyser and a replay is analysed by it; a given analyser is the one `get_match_replay` asks; with no champion the server builds and a replay has no analysis.
- **U008-PROTOCOL** (`test_history.py`, `test_analysis.py`): the models' bounds, the required nullable key, the mapper.
- **M001-TIMING**: the time to analyse a 400-frame replay, in Q005 (a script in the session's scratch folder builds a 400-event log with the decider and times `analyse_frames`).

## Risk Assessment

- **R001-ROUNDING**: `flipped()` rounds the win once; the sides' wins sum to one within 1e-15 and the tests say so with a tolerance, not equality.
- **R002-THREAD-SAFETY**: the evaluator holds a read-only network and no state (ADR-012), so worker threads may share it.
- **R003-NETWORK-ON-THE-WRONG-POSITIONS**: the network was trained on positions before a roll; its values for positions in the middle of a game are the ones the search uses at every leaf, so they are what it knows best. A frame after a double is a position the network values as it values any other: cubeless, which the viewer says (BG-70).

## Open Questions

Every question is decided.

### Q001-WHAT-IS-ANALYSED

**Decision:** a frame's analysis is the network's cubeless chances in the position of its game's board with the side on turn on roll, for a single game: not the match equity, not a solved position, and not conditional on the dice that are on the board. It is expressed for both sides: `white` and `black`, each with the chance of a win, of a gammon or better, of a backgammon, and its cubeless equity, from -3 to +3. `black.win` is `1 - white.win`; one side's gammon chance of losing is the other's `gammon`.
**Rationale:** the ticket says "from White's point of view"; giving both sides spares each client the flip, and the pairs are the same five numbers of the network plus the equity (a win chance and its complement, two gammon chances, two backgammon chances).

### Q002-WIRE-SHAPE

**Decision:** `ReplayFrame.analysis: PositionAnalysis | None`, with `PositionAnalysis{white, black}` of `SideChances{win, gammon, backgammon, equity}`, in the new module `backgammon_protocol.analysis` (BG-66 reuses it). The key is required and nullable, as every key of the protocol is (spec BG-19; `test_every_key_of_every_model_is_required_null_or_not`, and FastAPI's copy of a schema must equal the protocol's): the server always writes it, `null` when it has nothing. "Optional" in BG-44 Q006 and in the ticket is read as nullable. The change is additive for every reader that ignores the fields it does not know, the existing viewer's Zod schemas among them; `protocol_version` does not move: it versions the WebSocket messages, and a replay frame is a REST body.
**Rationale:** a default would have made the key optional in the JSON Schema and broken the protocol's one rule about keys; the frontend's types gain a field it does not read, and its fixtures, regenerated, carry `analysis: null`.

### Q003-WHICH-FRAMES-CARRY-WHAT

**Decision:**

| Frame (its event, the state after it) | `analysis` |
|---|---|
| `match_created`, `game_started`, a tied `opening_rolled`: no game on the board | `null` |
| any event of a game in progress: its board, the side on turn on roll (so `opening_rolled`, `dice_rolled`, `cube_offered`, `cube_taken`, `resign_offered`, `resign_rejected` and `turn_passed` carry the position they leave, which a roll, an offer and a rejection do not change) | the network's |
| `play_made` that does not end the game | the network's, for the opponent on roll |
| the play, `cube_dropped` or `resign_accepted` that ends a game, then its `game_won`, then a `match_won` | the exact result of the game: the winner's win 1, gammon 1 if the game was won by a gammon or a backgammon, backgammon 1 if by a backgammon, equity `+1`, `+2` or `+3`; the loser's all 0 and the opposite equity |
| `match_forfeited` | `null` |

**Rationale:** the ticket asks for the exact result at the end of a game and the preceding position for frames that change nothing; the table follows from the engine's events (a `play_made` that bears off the last checker is followed by `game_won` in the same command, so the position after it has no network value: its board is a finished game). The result is read from the `game_won` event, never guessed from a board, because a drop and a resignation end a game on a board that is still in play. A forfeit is the match's end, not a game's result.

### Q004-PORT-SHAPE

**Decision:** the port is async, takes engine values (`Board` and `Side`, not wire views) and answers `PositionAnalysis` values of the application, or `None`. "Positions as match views" in the ticket is read as the application's match states: the application imports no protocol model (ADR-002), and the mapping to the wire is `analysis_view` in the delivery layer.
**Rationale:** `None` for "cannot" keeps the use case free of a second error path: the use case's reading of it is the same for a missing champion and for a failing one.

### Q005-OFF-THE-LOOP-AND-TIMING

**Decision:** the adapter runs the batch with `asyncio.to_thread`, which the ticket allows.
**Measured** (this machine, macOS, the committed champion, a seeded 400-event money-game log whose 395 frames that show a position hold 198 distinct ones; medians of 20 runs):
- the network alone on 400 positions: 0.6 ms (0.3 ms for 200); loading the champion: 4 ms, once;
- the adapter on the 198 distinct positions, thread included: 0.8 ms;
- `analyse_frames` on the 400 frames, from the folded log to the mapping: 1.3 ms;
- for comparison, what every replay page pays anyway: `fold_events` of the 400 events 4.5 ms, and the wire frames written as JSON 7.4 ms.

**Rationale:** the work is small; the thread keeps the event loop free if the network grows, and NumPy releases the interpreter lock in its matrix products. The budget that a test enforces for a page of 500 positions through the real adapter is 0.5 s, a wide margin over the ~1 ms measured, for a loaded CI machine; the page's real cost is the fold and the JSON, not the analysis.

### Q006-NO-CACHE

**Decision:** no cache of analyses by match id and page (a deviation from the ticket's AC 5).
**Rationale:** the ticket asked for one before it could say what the analysis costs. Measured, the network takes 0.6 ms for 400 frames and the whole analysis of a page costs less than the fold of the log that every page already pays (Q005); a cache would save a fraction of that, and add a bounded store, a rule for matches in progress and a test for each. A position's value never changes, so the batch's deduplication (Q007) already removes what repeats. If a larger network or a longer match makes the analysis matter, the place for a cache is the adapter, keyed by position, which is safe for matches in progress too.

### Q007-DEDUPLICATION

**Decision:** `analyse_frames` sends the page's distinct positions, in order of first appearance, in one call, and gives each frame the analysis of its position.
**Rationale:** a roll and a rejected offer repeat the position they follow (the ticket's implementation note); the key is the position itself (`AnalysisPosition` is frozen and hashable).

### Q008-ALL-OR-NOTHING

**Decision:** an analyser that answers `None`, a missing analyser and a page with no analysable frame all give an empty mapping, so every frame of the page has `analysis: null`; a page's exact results are not kept when the network is missing.
**Rationale:** the viewer draws a chart from a whole replay or not at all (BG-70: no analysis, no chart); a chart with only its endings would mislead.

### Q009-COMMENTARY

**Decision:** `analyse_state(analyser, state)` returns the `PositionAnalysis` of the position of a match state, or `None` when the state has no position to value (no game, or the game or match is over) or the analyser cannot. BG-66 calls it with the state after a bot's play and reads the bot's side with `analysis.of(side)`.
**Rationale:** the commentary reads the same port as the replay, so there is one path to the network; a finished game needs no analysis, and the template says the game is won.

### Q010-WIRING-AND-IMAGE

**Decision:** `build_application` takes `analyser: PositionAnalyser | None = None`; `None` means the champion's (`champion_analyser()`, loaded once for the process by `champion_evaluator`'s cache); `Application.analyser` keeps it for BG-66. A test that wants no analysis passes an analyser that answers `None`, or builds `GetMatchReplay` with none.
**Rationale (the image, read and checked, not built):** the champion is committed in `backend/ai/src/backgammon_ai/models/champion/`, inside the package, and BG-55's test pins its place; `uv sync --frozen --no-dev --no-editable --package backgammon-server` builds `backgammon-ai` as a wheel with `uv_build`, and `uv build --package backgammon-ai --wheel` lists `models/champion/weights.npz`, `manifest.json` and `gating-report.json` in it; `.dockerignore` is an allowlist that keeps `backend` and leaves out only `backend/*/tests`, `backend/*/benchmarks`, `backend/training` and caches, so the model files reach the build context; and numpy is a dependency of `backgammon-ai`, so it is in the closure. Nothing in the Dockerfile or `.dockerignore` changes.

### Q011-FIXTURES

**Decision:** regenerate `protocol-messages.json` with its generator: the existing replay's frames now carry `analysis: null`, and a new fixture `match-replay-analysed` shows frames 11 to 15 of Alice's match (a play, the resignation offer after it, the resignation accepted, the game won, the next game started): the first two carry the same illustrative chances, the next two the exact result of Black's gammon, the last `null`.
**Rationale:** the protocol package cannot import the network, so the numbers of the example are written into the generator and say so in the fixture's description; the contract tests of both languages read the new fixture through the schema, which checks the shape.

### Q012-FILES

`backend/protocol/src/backgammon_protocol/` (`analysis.py` new; `history.py`, `mappers.py`, `__init__.py` changed), `backend/protocol/tests/` (`test_analysis.py` new; `test_history.py`, `test_package.py`, `protocol_fixtures.py`), `backend/server/src/backgammon_server/` (`application/analysis.py` new; `application/chances.py` new, `application/ports.py`, `application/get_match_replay.py`, `application/__init__.py`, `infrastructure/analysis.py` new, `api/views.py`, `api/history.py`, `api/__init__.py`, `main.py`), `backend/server/tests/` (`test_position_analysis.py`, `test_td_position_analyser.py` new; `test_get_match_replay.py`, `test_api_history.py`, `test_api_views.py`, `test_composition_root.py`, `test_package.py`, `server_harness.py`, `server_fakes.py`), `contracts/` (regenerated), `frontend/src/shared/api/generated/` (regenerated), `.knowledge/02-protocol/` (`03-message-reference.md`, `04-rest-api.md`), `.knowledge/02-protocol/01-overview.md` (the schema count), `.knowledge/03-ai/09-td-network.md`, `.knowledge/artifacts/architecture/architecture.md`, `contracts/README.md`.

## Results

- **Timing** (Q005): a 400-frame replay is analysed in 1.3 ms (median of 20; 395 frames show a position, 198 are distinct); the network alone takes 0.6 ms for 400 positions. `fold_events` of the same events takes 4.5 ms and the wire frames as JSON 7.4 ms, so the analysis is the cheapest part of a replay page.
- **Tests:** `uv run pytest backend/protocol backend/server`: 2,712 passed (the PostgreSQL tests are skipped without Docker); every new and changed module of the server and the protocol is at 100% line and branch coverage (the report skips covered files and lists none of them).
- **Gates:** `make check` exit 0, the contract drift check included (95 schemas: `Chance`, `Equity`, `PositionAnalysis` and `SideChances` are new); the frontend's type-check, tests and coverage pass unchanged.
- **Deviations from the acceptance criteria:** the in-process cache by match id and page is not built (Q006); `analysis` is nullable and always written rather than optional with a default (Q002); the port takes the application's boards and sides, not wire match views (Q004).
