# Spec: GNU Backgammon Position ID and Match ID codecs

**File:** `.knowledge/artifacts/tickets/BG-11/spec.md`
**Task ID:** BG-11
**Created:** 2026-12-23
**Status:** Implemented

---

## Overview

- **Summary.** Add `backgammon_engine.codecs`: GNU Backgammon's Position ID (14 base64 characters for the 80-bit position key of BG-8) and Match ID (12 base64 characters for the bit fields of a match: cube, turn, Crawford flag, game state, offers, dice, length, scores and the Jacoby flag), each with an encoder and a strict decoder. The Position ID is the base64 form of `position_key`, so the key is shared, not rewritten. The Match ID maps BG-12's `MatchState` to GNU Backgammon's fields and back; every field mapping, and every place where the engine's state and the format do not match, is decided and documented here. The golden fixtures gain a `position_id` field that a test keeps equal to the engine's encoding, and the side order of BG-8's key is checked against an asymmetric Position ID.
- **Problem.** Positions and match states need a compact, standard text form: to import a position from GNU Backgammon or eXtreme Gammon, to export one for analysis, to name fixtures, and from M3 to store in a database column (PRD FR-111). Both formats are fixed by GNU Backgammon, not by us, so the codecs must reproduce its bits exactly, and every engine state that a 12-character Match ID cannot hold must be found and handled on purpose rather than by accident. BG-8 also left one question open: its key writes the side not on roll first, which the symmetric starting position cannot confirm (BG-8 Q006).
- **Goals.**
  - Exact codecs: the documented vectors decode to the documented positions and states, the starting position included, and hand-derived vectors cover every field.
  - Round trips in both directions as properties: decoding an encoded value gives it back, and every string the decoder accepts encodes back to itself.
  - Strict, actionable errors from the engine's hierarchy for every malformed or unsupported ID.
  - The golden fixtures and the legal-move graph fixtures carry their Position IDs, kept in step with the engine by tests.
  - A game-domain page with a worked decoding example; a small, measured CI cost.

## Success Criteria

- **S001-POSITION-ID-CODEC**: `encode_position_id(board, side)` returns GNU Backgammon's Position ID of `board` with `side` on roll, and `decode_position_id(position_id, side, variant)` returns the board; the standard start encodes to `4HPwATDgc/ABMA` (AC 2).
- **S002-MATCH-ID-CODEC**: `encode_match_id(state)` returns GNU Backgammon's Match ID of a `MatchState`, and `decode_match_id(match_id, position_id, settings=..., game_number=...)` returns the state; the field mapping (M003, M004) and the states the format cannot hold (M005) are documented (AC 1).
- **S003-ROUND-TRIPS**: Hypothesis properties pass for both codecs: decoding an encoded value gives it back for every representable value, and decoding then encoding gives back every string the decoder accepts (AC 1).
- **S004-VECTORS**: the documented vectors (the starting Position ID `4HPwATDgc/ABMA`, the manual's Match ID `QYkqASAAIAAA`) and hand-derived vectors for every field decode to the expected values and encode back (AC 2).
- **S005-INVALID-IDS**: malformed IDs raise `InvalidPositionIdError` or `InvalidMatchIdError`, both `InvalidValueError`s, with a message that quotes the ID, names what is wrong and says what is allowed (AC 3).
- **S006-GOLDEN-POSITION-IDS**: every golden fixture carries its `position_id`, and the legal-move graph fixtures carry theirs; tests fail when a field and the engine disagree; `contracts/README.md` describes the field (AC 4).
- **S007-KEY-SIDE-ORDER**: the side order of BG-8's key is checked against an asymmetric Position ID derived by hand, with the derivation recorded in Q002; the key is fixed if it is wrong.
- **S008-COVERAGE-AND-PURITY**: `make test-backend` keeps the engine at 100% branch coverage; the engine still has no runtime dependency, does no I/O, draws no random number and reads no clock (AC 5).
- **S009-DOCUMENTED**: reST docstrings with runnable examples (PY405); a game-domain page on the IDs with a worked decoding example; the indexes, the vocabulary page and the move-rules page updated; `make docs` passes (DoD).
- **S010-CI-TIME**: the added CI time is measured back to back with the baseline and stays small (N006).

## Requirements Analysis

**Functional Requirements**

- **F001-ERRORS**: `errors.py` gains `InvalidPositionIdError` and `InvalidMatchIdError`, both subclasses of `InvalidValueError` (so `EngineError`s and `ValueError`s). Each is raised for a string that is not a valid ID of its kind, and for a value that its format cannot hold (Q012).
- **F002-ENCODE-POSITION-ID**: `encode_position_id(board, side) -> PositionId` writes `position_key(board, side)`, padded with zero bytes to 10 bytes, in base64 without the `==` padding: 14 characters (L001). A variant with more than 15 checkers a side does not fit 80 bits and raises `InvalidPositionIdError`.
- **F003-DECODE-POSITION-ID**: `decode_position_id(position_id, side, variant=STANDARD) -> Board` reverses F002 for the side on roll `side`, accepting exactly the strings F002 can produce (L002, V001 to V006, Q005).
- **F004-ENCODE-MATCH-ID**: `encode_match_id(state) -> MatchId` writes the fields of M003 from the state as M004 maps them, in base64: 12 characters (L003, L004). Every state encodes, except values outside the fields' ranges (V018), which raise `InvalidMatchIdError` (Q011).
- **F005-DECODE-MATCH-ID**: `decode_match_id(match_id, position_id=None, *, settings=None, game_number=None) -> MatchState` reverses F004, accepting exactly the strings F004 can produce for the given settings (L005, V007 to V017, Q005). The board comes from the Position ID, decoded with the side on roll that the Match ID names; a Match ID that records no game needs no Position ID (Q006).
- **F006-OUT-OF-BAND-VALUES**: what the Match ID does not hold comes from the arguments. `settings` gives the Crawford rule, the maximum cube and the variant, and must agree with the ID's length and Jacoby flag; without it, the decoder builds settings with the ID's length and Jacoby flag, the Crawford rule in matches, a maximum cube of 64 and standard backgammon. `game_number` defaults to 1 when the ID records a game and 0 otherwise (Q006).
- **F007-CRAWFORD-STATUS**: the Crawford flag is set exactly when the state's status is `CRAWFORD`. Decoding gives `CRAWFORD` when the flag is set; otherwise `POST_CRAWFORD` when the settings use the Crawford rule, the length is at least 2 and a side has exactly `length - 1` points, as GNU Backgammon infers it; otherwise `NONE` (L006, Q008).
- **F008-PHASES**: the phase, the game, the offers and the dice map to the Match ID's game state, turn, double and resignation fields and dice as in M004; finished games are game state 2, and game states 3 and 4 (a game ended by a resignation or a dropped double) are refused on decoding (Q007, Q009).
- **F009-PUBLIC-API**: `backgammon_engine.codecs` declares `__all__`; `backgammon_engine` re-exports `PositionId`, `MatchId`, the four functions and the two errors (PY201).
- **F010-KEY-SIDE-ORDER**: BG-8's `position_key` keeps or changes its side order according to the check of Q002, and its docs say how the order was confirmed.
- **F011-GOLDEN-POSITION-IDS**: every fixture of `contracts/fixtures/golden-positions.json` gains `position_id`, the Position ID of its board with `dice.roller` on roll; the golden loader reads it and a test checks it against the engine, both ways (Q013).
- **F012-GRAPH-FIXTURE-POSITION-IDS**: the exporter of `contracts/fixtures/play-graphs.json` writes each fixture's `position_id`; the file is regenerated, and its drift test keeps it in step (Q013).
- **F013-CONTRACTS-README**: `contracts/README.md` documents `position_id` in the fixture table, the example and the steps to add a golden.
- **F014-DOCS**: a new page, `.knowledge/01-game-domain/06-position-and-match-ids.md`, explains both IDs with a worked decoding example, the field mapping, what the Match ID cannot hold, the errors and the tests; the chapter and master indexes list it; the vocabulary page shows the new errors; the move-rules page points to it from its section on position keys (Q015).

**Non-Functional Requirements**

- **N001-PURITY**: the codecs import only the standard library (`base64`, `string`, `dataclasses`, `typing`) and the engine's own modules; no I/O, no random number, no clock (ADR-002, ADR-004). `lint-imports` and `deptry` stay green.
- **N002-TYPES-AND-IMMUTABILITY**: `PositionId` and `MatchId` are `NewType`s of `str` (PY105); constants are `Final` (PY108); the private field layout is a frozen, slotted dataclass (PY301); mypy `--strict` passes with no `Any` (PY109, PY118).
- **N003-ACTIONABLE-ERRORS**: every refusal quotes the ID, names the field or the rule, and says what is allowed (PY513); an error raised by a value object while building the decoded value is re-raised as the codec's error, chained with `from` (PY502).
- **N004-DOCSTRINGS**: reST docstrings on every public module, class and function (PY400, PY401), with examples run as doctests (PY405, Y413).
- **N005-COVERAGE**: the engine stays at 100% branch coverage (Y416).
- **N006-CI-TIME**: the new and changed tests add a few seconds at most to the CI backend job (`HYPOTHESIS_PROFILE=ci make test-backend`: 117.1 s and 121.5 s for pytest in two runs before the change, 1,263 tests), measured back to back (Q014).
- **N007-CHEAP-CODECS**: encoding and decoding cost tens of microseconds: a few bit operations, one base64 call and one value object per field group. No timing is asserted.

**Dependencies**

- **D001-BG-8-KEY-AND-GOLDENS**: `position_key` (the key and its layout, Q006), the golden file, its loader `goldens.py` and its suite (PR #18).
- **D002-BG-12-MATCH-STATE**: `MatchState`, `GameState`, `MatchSettings`, `Score`, `Cube`, `Dice`, `Phase`, `WinLevel`, `CrawfordStatus` and their invariants (V001 to V007 of BG-12), the decider and its state machine (PR #21, which this branch is stacked on).
- **D003-BG-10-GRAPH-FIXTURES**: the graph exporter `graph_fixtures.py` and its drift test (PR #20).
- **D004-NO-NEW-TOOLS**: the standard library's `base64` and `string` in the engine; Hypothesis and pytest in the tests. Nothing is installed. GNU Backgammon is not installed: a cross-check needs the owner's approval (R001).
- **D005-DOWNSTREAM**: M3's persistence stores the IDs (the ticket); BG-19 may carry them in DTOs; the frontend's fixture readers ignore the new optional field (BG-14).

**Edge Cases**

- **E001-SYMMETRIC-START**: the starting position has the same Position ID whichever side is on roll.
- **E002-EVERY-CHECKER-OFF**: a board with every checker borne off has an all-zero key: `AAAAAAAAAAAAAA`.
- **E003-SMALL-VARIANTS**: a variant with fewer than 15 checkers has a shorter key, padded with zero bytes to 10; decoding needs the variant, since the borne-off checkers are implied by its count.
- **E004-LARGE-VARIANTS**: a variant with more than 15 checkers a side cannot be encoded.
- **E005-NON-CANONICAL-STRINGS**: base64 padding (`=`), the URL-safe alphabet (`-`, `_`), whitespace, a last Position ID character whose four padding bits are not zero, and bits after both sides' 25 slots are refused, never normalised.
- **E006-CENTRED-CUBE-ABOVE-1**: a centred cube above 1 (BG-7 Q005) round-trips: the owner field says "centred" whatever the value.
- **E007-RESIGNATION-AFTER-ROLLING**: a resignation offered after rolling keeps its dice in the Match ID; one offered before rolling has none.
- **E008-NO-GAME**: a new match, the state between `GameStarted` and the opening roll, and a match forfeited before its first game have no game: game state 0, with fixed values in the fields a game would fill.
- **E009-FINISHED-GAMES**: a finished game is game state 2, however it ended; IDs with game state 3 (resigned) or 4 (dropped) are refused, since the state cannot say how a game ended.
- **E010-MATCH-OVER**: a finished game in a match where one side has reached the length decodes as `MATCH_OVER` with that side as winner; both sides at or past the length is refused.
- **E011-FORFEITS**: a match ended by a forfeit encodes as its last game (or as no game), and decodes as `GAME_OVER`: the forfeit is not in the format.
- **E012-CRAWFORD-HISTORY**: during a game the Crawford status always round-trips; between games right after a side first reaches `length - 1`, and at the end of a match won by the leader in a post-Crawford game, it does not (Q008).
- **E013-ONE-POINT-MATCHES**: both sides start a one-point match at `length - 1 = 0`; no post-Crawford status is inferred for a length below 2.
- **E014-JACOBY**: in money sessions the Jacoby flag round-trips; in matches the bit must be clear.
- **E015-FIELD-LIMITS**: a length or score of 32767 and a cube of 32768 encode; 32768 points and a cube of 65536 do not.
- **E016-SETTINGS-THAT-DISAGREE**: settings with another length, or another Jacoby rule, than the Match ID are refused; settings without the Crawford rule refuse a Crawford flag; a cube above the settings' maximum is refused.
- **E017-POSITION-ID-OF-NO-GAME**: when the Match ID records no game, a Position ID may be given; it is checked but not used.

**Out of Scope**

- GNU Backgammon's combined "GNUBG ID" (`PositionID:MatchID`), eXtreme Gammon's XGID, and match files (`.mat`, `.sgf`).
- Storing IDs in a database (M3) and carrying them on the wire (BG-19); reading them in the frontend.
- A cross-check against a running GNU Backgammon, which needs the owner's approval to install it (R001, R002).
- Other variants' Position IDs beyond "up to 15 checkers a side": Nackgammon and Hypergammon are not registered (BG-7).
- Recording how a game ended, or a forfeit, in `MatchState` so that more states round-trip: that would change BG-12's state for a format's sake (Q009).

## Technical Approach

- **Strategy.** Test-first (Y415), from the bottom up: the two errors; the Position ID, with its vectors, refusals and round-trip properties; the key's side order, checked by the asymmetric vector; the Match ID's bit layout, then its encoder and decoder field by field, with the documented and hand-derived vectors, the refusals, the out-of-band values and the round-trip properties; then the goldens, the graph fixtures, the state machine's invariant and the docs.
- **One module.** `codecs.py` holds both codecs (as the ticket names), next to `keys.py`. The Position ID encoder calls `position_key` (Z203); its decoder reads the same layout back, and the round-trip properties tie the two together.
- **Exact bits.** The Match ID is a 72-bit little-endian integer read and written with a private table of `(offset, width)` fields (M003), so each field is one line and the layout reads like GNU Backgammon's manual.
- **Strict decoding.** Each decoder accepts exactly the strings its encoder produces (Q005): it refuses every string whose re-encoding would differ, with a specific message. The string round-trip property therefore holds for every accepted string, which a property checks over random and mutated IDs.
- **What the Match ID cannot hold.** The format has no board (the Position ID has it), no Crawford rule, maximum cube, variant or game number (the arguments supply them), no post-Crawford flag (inferred from the score, as GNU Backgammon does), no "match over" state (inferred from the score) and no forfeit (lost). Encoding is total within the fields' ranges (Q011); decoding refuses what it cannot rebuild exactly. M005 lists the states that round-trip.
- **Technology.** Standard library only: `base64` for the alphabet, `string` for its characters. Hypothesis and pytest in the tests.
- **Integration points.**
  - `backend/engine/src/backgammon_engine/`: `codecs.py` (new), `errors.py`, `__init__.py`; `keys.py` only if Q002 required it.
  - `backend/engine/tests/`: `test_position_id.py`, `test_match_id.py`, `test_codec_properties.py` (new); `test_errors.py`, `test_package.py`, `goldens.py`, `test_goldens.py`, `graph_fixtures.py`, `test_graph_fixtures.py`, `test_match_machine.py` (extended).
  - `contracts/fixtures/golden-positions.json`, `contracts/fixtures/play-graphs.json` (regenerated), `contracts/README.md`.
  - `.knowledge/01-game-domain/` (new page, index, vocabulary and move-rules pages) and `.knowledge/index.md`.

### Related ADRs

- `ADR-002 - Layering and package boundaries` (the codecs live in the pure engine: standard library only, no I/O)
- `ADR-003 - Server-authoritative legal-move graph` (GNU Backgammon's position key identifies positions; the Position ID is its text form)
- `ADR-004 - Event-sourced match decider` (the match state the Match ID encodes; the log, not the IDs, stays the source of truth)
- `ADR-006 - Contract code generation` (the shared fixtures in `contracts/fixtures/` gain an optional field)
- No new ADR: the decisions below are local to the codecs and the fixtures, and are recorded as Q### entries.

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY and Y107-COHESION: both GNU Backgammon formats in one module, each in its own section; the key stays in `keys.py`.
  - Y314-MAGIC-NUMBERS: the field offsets and widths, the lengths and limits are named constants.
  - Y404-PARAMETRIZE, Y407-TEST-DATA, Y412-TEST-HELPERS, Y413-DOCTEST, Y414-PROPERTY-TESTING, Y415-TDD, Y416-TEST-COVERAGE, Y406-INTEGRATION-TESTS (the golden and graph fixtures).
- **Anti-patterns avoided:**
  - Z203-MISSING-ABSTRACTION: the Position ID is built on `position_key`, not a second copy of the layout.
  - Z107-DATA-CLUMPS: the decoder takes the `MatchSettings` the ID lacks, not loose copies of three of its fields.
  - Z108-PRIMITIVE-OBSESSION: `PositionId` and `MatchId` rather than bare strings in signatures.
  - Z113-SPECULATIVE-GENERALITY and Z202-PREMATURE-ABSTRACTION: no codec classes or registry; no combined GNUBG ID or XGID.
  - Z304-MISSING-EDGE-CASES: E001 to E017, each with a test.
  - Z305-SLOW-TESTS: the properties are cheap and the state machine's examples are reused (Q014).
  - Z308-TEST-CODE-IN-PRODUCTION: strategies, builders and the fixture loader stay in the tests folder.
- **Python:**
  - PY302-PURE-FUNCTIONS: four pure functions. PY105-NEWTYPE: the two ID types. PY108-FINAL: the constants. PY301-FROZEN-DATACLASSES: the private field type.
  - PY501-EXCEPTION-HIERARCHY, PY507-CUSTOM-EXCEPTIONS, PY502-RAISE-FROM, PY512-VALIDATION-EXCEPTIONS, PY513-ERROR-MESSAGES: the two errors, their chaining and their messages.
  - PY201-PUBLIC-API, PY400 to PY405: `__all__` and the docstrings.
- **Python anti-patterns avoided:** PZ115-DATACLASS-WITH-BEHAVIOR (the field type holds data only), PZ103-TYPE-CASTING-WITHOUT-VALIDATION (dice faces are checked before they become `Dice`), PZ206-MUTABLE-RETURN-INTERNAL.

## Detailed Component Design

- **C001-ERRORS**: `errors.py`.
  - `InvalidPositionIdError(InvalidValueError)`: "a string is not a valid Position ID, or a position does not fit one".
  - `InvalidMatchIdError(InvalidValueError)`: "a string is not a valid Match ID, or a match state does not fit one".
  - **Follows:** PY501, PY507. **Avoids:** PY509.

- **C002-POSITION-ID**: the Position ID part of `codecs.py`.
  - Public interface: `PositionId = NewType("PositionId", str)`; **A001-ENCODE-POSITION-ID**, `encode_position_id(board: Board, side: Side) -> PositionId`; **A002-DECODE-POSITION-ID**, `decode_position_id(position_id: str, side: Side, variant: Variant = STANDARD) -> Board`.
  - Algorithms: L001, L002.
  - Errors: `InvalidPositionIdError` for V001 to V006 and for E004.
  - **Follows:** PY302, PY105, Z203. **Avoids:** Z108.

- **C003-MATCH-ID**: the Match ID part of `codecs.py`.
  - Public interface: `MatchId = NewType("MatchId", str)`; **A003-ENCODE-MATCH-ID**, `encode_match_id(state: MatchState) -> MatchId`; **A004-DECODE-MATCH-ID**, `decode_match_id(match_id: str, position_id: str | None = None, *, settings: MatchSettings | None = None, game_number: int | None = None) -> MatchState`.
  - Internal data: `_Field(offset, width)` (frozen, slotted) and one `Final` constant per field (M003).
  - Algorithms: L003 to L006.
  - Errors: `InvalidMatchIdError` for V007 to V018; `InvalidPositionIdError` from the Position ID it is given; `InvalidSettingsError` is never raised by the decoder itself (it builds valid settings or takes the caller's).
  - **Follows:** PY302, PY105, PY108, Y314. **Avoids:** Z107, PZ115.

- **C004-PUBLIC-API**: `backgammon_engine/__init__.py` re-exports `MatchId`, `PositionId`, `decode_match_id`, `decode_position_id`, `encode_match_id`, `encode_position_id`, `InvalidMatchIdError` and `InvalidPositionIdError` in its sorted `__all__`. Module graph, still acyclic (Z101): `codecs` imports `board`, `cube`, `dice`, `errors`, `keys`, `points`, `side`, `state` and `variants`; nothing imports `codecs`.

- **C005-GOLDEN-FIXTURES**: `contracts/fixtures/golden-positions.json` gains `position_id` in each of its 61 fixtures (after `dice`); `goldens.py` reads it into `Golden.position_id` (`str | None`: optional in the format, so a new golden without it loads and the test names the value to add); `test_goldens.py` checks it both ways; the loader's faulty-field test gains a case.

- **C006-GRAPH-FIXTURES**: `graph_fixtures.py` writes `position_id` in each exported fixture (after `dice`) and mentions it in its note; `contracts/fixtures/play-graphs.json` is regenerated; `test_graph_fixtures.py` also checks that each graph fixture's ID is its golden's.

- **C007-TEST-SUPPORT**:
  - `test_position_id.py` and `test_match_id.py`: the vectors (T001) and the refusals, with the hand derivations in comments.
  - `test_codec_properties.py`: the strategies of L007 (representable match states, Match IDs from random field values, random and mutated Position IDs) and the four properties U016 to U019.
  - `test_match_machine.py`: one more invariant, U020, on the states the machine reaches.

- **C008-DOCS**: the new page (F014), its index entries, the vocabulary page (the two errors in the hierarchy diagram and the invariants table, the codecs in its list of modules), the move-rules page (the key's side order is confirmed; a link to the new page), `contracts/README.md` (F013) and the engine's `README.md` line stays as it is.

**Algorithms**

- **L001-ENCODE-POSITION-ID**: `key = position_key(board, side)`; if it has more than 10 bytes (more than 15 checkers a side), raise; append zero bytes up to 10; return its base64 text without the final `==`.
- **L002-DECODE-POSITION-ID**:
  1. Refuse anything but 14 characters of the standard base64 alphabet (V001, V002).
  2. Decode them, with `==` appended, into 10 bytes; refuse the string if encoding those bytes does not give it back, which means the last character sets some of its four padding bits (V003).
  3. Read the bytes as one little-endian integer. For the side not on roll, then the side on roll, and for each of its slots 1 to 24 then 25 (the bar), count the `1` bits up to the next `0` bit; refuse a side as soon as it has more checkers on the board than the variant has (V004).
  4. Refuse any `1` bit after the 50th `0` (V005). Each side's borne-off count is the variant's checkers minus those on the board.
  5. Build the `Board`, the first half for `side.opponent` and the second for `side`; re-raise a board error (a point held by both sides) as `InvalidPositionIdError` (V006).
- **L003-MATCH-ID-LAYOUT**: the 72 bits of M003, bit `i` in bit `i % 8` of byte `i // 8` (the Position ID's packing); 9 bytes are 12 base64 characters, with no padding.
- **L004-ENCODE-MATCH-ID**: refuse values outside the fields (V018); set each field from the state as M004 says; write the integer as 9 little-endian bytes in base64.
- **L005-DECODE-MATCH-ID**:
  1. Refuse anything but 12 characters of the alphabet (V007, V008); read the 72-bit integer; refuse set unused bits (V009).
  2. Read the fields; refuse an owner of 2 (V010), a game state other than 0, 1 or 2 (V011), a die of 7 or a single rolled die (V012).
  3. Check the fields against the game state (V013 to V015): no game; a game being played, with at most one offer; a finished game.
  4. Work out the settings: the caller's, which must agree with the ID's length and Jacoby flag (V016), or defaults (F006); a Jacoby flag in a match is refused (V016).
  5. Work out the phase (M004), the winner (a finished game in a match with one side at or past the length; two such sides are refused, V015), the Crawford status (L006), the resignation level and the game number.
  6. Decode the Position ID with the side on roll and the settings' variant when the ID records a game (missing: V017), or check it when it does not (E017).
  7. Build the `MatchState`; re-raise an `InvalidStateError` (the Crawford flag without the rule, a cube in the Crawford game, a cube above the maximum, a negative game number) as `InvalidMatchIdError` (V017).
- **L006-CRAWFORD-STATUS**: `CRAWFORD` if the flag is set; else `POST_CRAWFORD` if the settings use the Crawford rule, the length is at least 2, and White's or Black's score is exactly `length - 1`; else `NONE`.
- **L007-TEST-STRATEGIES** (tests):
  - `representable_states()`: settings (matches of 1, 2, 3, 5, 7, 25 or 32767 points with or without the Crawford rule, or money sessions with or without the Jacoby rule; maximum cubes from 1 to 32768; standard backgammon or a generated variant); a phase; scores that suit it (below the length in `GAME_OVER` with a game, exactly one side at or past it in `MATCH_OVER`); a game for the phases that need one (a board of the variant, a side on turn, a cube within the maximum, dice where the phase has them), and for `GAME_OVER` sometimes none; the Crawford flag, drawn when the rule applies, and the status L006 gives (with a centred cube at 1 in the Crawford game); a level for `RESIGN_OFFERED`; any game number.
  - `match_id_fields()`: every field drawn over its whole width, small values (the valid ones for most fields) most likely, then packed; decoded with a fixed valid Position ID and the default settings.
  - `position_id_texts()`: random strings over the alphabet, and valid IDs of random boards with one character replaced.
  - Every string one bit away from a valid ID: the 84 bits of a Position ID (padding included) and the 72 of a Match ID, each flipped in turn, decoded with the original's side, Position ID, settings (or the defaults) and game number.
  - Scores are drawn near the end of the match (`length - 1`, `length - 2`, `length`) two times in three, and the usual values first in every sample, since Hypothesis favours the first entries: otherwise post-Crawford states hardly ever come up.

## Data Model

- **M001-POSITION-ID**: `PositionId`, a `NewType` of `str`: 14 characters of the base64 alphabet `A-Z a-z 0-9 + /`, the key of a position with a given side on roll.
- **M002-MATCH-ID**: `MatchId`, a `NewType` of `str`: 12 characters of the same alphabet.
- **M003-MATCH-ID-FIELDS**: the bits, from bit 0, the lowest bit of the first byte (GNU Backgammon's manual numbers them from 1):

| Bits | Width | Field | Values |
|---|---|---|---|
| 0-3 | 4 | Cube | log2 of the cube's value: 0 to 15, a cube of 1 to 32768 |
| 4-5 | 2 | Cube owner | 0 player 0, 1 player 1, 3 centred |
| 6 | 1 | Player on roll | the player whose turn it is, or who rolled |
| 7 | 1 | Crawford | 1 in the Crawford game |
| 8-10 | 3 | Game state | 0 no game started, 1 playing, 2 game over, 3 resigned, 4 dropped |
| 11 | 1 | Turn | the player who must act now: the player on roll, or the one answering an offer |
| 12 | 1 | Double | 1 while a double is offered |
| 13-14 | 2 | Resignation | 0 none, 1 single, 2 gammon, 3 backgammon, while it is offered |
| 15-17 | 3 | First die | 0 not rolled, else 1 to 6 |
| 18-20 | 3 | Second die | 0 not rolled, else 1 to 6 |
| 21-35 | 15 | Match length | 0 for a money game |
| 36-50 | 15 | Player 0's score | |
| 51-65 | 15 | Player 1's score | |
| 66 | 1 | Jacoby | set when a money game does not use the Jacoby rule (Q010) |
| 67-71 | 5 | Unused | 0 |

- **M004-STATE-MAPPING**: White is player 0 and Black player 1 (Q003).
  - Cube and owner: the game's cube; without a game, a centred cube at 1.
  - Player on roll: `game.turn`; player 0 without a game.
  - Crawford: `state.crawford is CRAWFORD`.
  - Length and scores: `settings.length` (0 for money), `score.white`, `score.black`.
  - Jacoby: set for a money session whose settings do not use the rule; clear otherwise.
  - The phase and its fields:

| Engine state | Game state | Turn | Double | Resignation | Dice |
|---|---|---|---|---|---|
| `GAME_OVER` or `MATCH_OVER` without a game | 0 | player 0 | 0 | 0 | none |
| `TURN_START` | 1 | the side on turn | 0 | 0 | none |
| `AWAITING_PLAY` | 1 | the side on turn | 0 | 0 | the dice, as rolled |
| `CUBE_OFFERED` | 1 | the doubler's opponent | 1 | 0 | none |
| `RESIGN_OFFERED` | 1 | the resigning side's opponent | 0 | the level | the dice if offered after rolling, else none |
| `GAME_OVER` or `MATCH_OVER` with a game | 2 | the side on turn | 0 | 0 | none |

  - Decoding game state 2 gives `MATCH_OVER`, with the winner, when the match has a length and one side's score has reached it; otherwise `GAME_OVER`.
  - Not in the Match ID: the board (the Position ID), the settings' Crawford rule, maximum cube and variant, and the game number (the arguments); the post-Crawford status (inferred, L006); the winner (inferred from the score); how a finished game ended; a forfeit.
- **M005-REPRESENTABLE-STATES**: a state round-trips (decoding its IDs with its own settings and game number gives it back) exactly when:
  1. its values fit the fields (V018);
  2. in `MATCH_OVER`, it is a match that kept its last game, whose winner has reached the length and whose loser has not;
  3. in `GAME_OVER` with a game, no side has reached the match's length;
  4. its Crawford status is the one L006 infers from its flag and score.
  - Every state the decider produces during a game (`TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED`, `RESIGN_OFFERED`) is representable: the score does not change during a game, a game that starts with a side at `length - 1` is the Crawford game or a post-Crawford one, and post-Crawford games keep the leader at exactly `length - 1`.
  - Three states the decider produces between games or at the end are not (E011, E012): a forfeited match (it decodes as `GAME_OVER`); the game-over state right after a side first reaches `length - 1`, before the Crawford game (it decodes as post-Crawford, as in GNU Backgammon); and a match won by the leader in a post-Crawford game while the trailer is below `length - 1` (it decodes with no Crawford status).
- **M006-FIXTURE-POSITION-ID**: in board fixture format version 1, the optional fixture field `position_id`: a string, the Position ID of `checkers` with `dice.roller` on roll. Golden and graph fixtures carry it.
- **Validation rules** (decoding, in this order; the codec's error unless stated):
  - **V001-POSITION-ID-LENGTH**: exactly 14 characters.
  - **V002-POSITION-ID-ALPHABET**: every character in `A-Z a-z 0-9 + /`; the message names the first other character and its place.
  - **V003-POSITION-ID-PADDING**: the last character's four low bits are zero: it is `A`, `Q`, `g` or `w`.
  - **V004-CHECKERS-PER-SIDE**: neither side has more checkers on the board than the variant's count.
  - **V005-NOTHING-AFTER-THE-SLOTS**: no bit is set after both sides' 25 slots.
  - **V006-A-POSSIBLE-POSITION**: the `Board` builds (no point held by both sides).
  - **V007-MATCH-ID-LENGTH** and **V008-MATCH-ID-ALPHABET**: 12 characters of the alphabet.
  - **V009-UNUSED-BITS**: bits 67 to 71 are zero.
  - **V010-CUBE-OWNER**: 0, 1 or 3.
  - **V011-GAME-STATE**: 0, 1 or 2; 3 and 4 are refused with the reason (Q009), 5 to 7 are not game states.
  - **V012-DICE**: each die is 0 or 1 to 6, and both are rolled or neither.
  - **V013-NO-GAME**: with game state 0, the cube is centred at 1, player 0 is on roll and to act, and there is no offer and no dice.
  - **V014-GAME-BEING-PLAYED**: with game state 1, at most one offer; while one is pending, the opponent of the player on roll acts, otherwise the player on roll does; a double has no dice.
  - **V015-FINISHED-GAME**: with game state 2, no offer and no dice, the player on roll acts, and in a match at most one side has reached the length.
  - **V016-SETTINGS-AGREE**: the Jacoby bit is clear in a match; given settings have the ID's length (`None` for 0) and, for money, its Jacoby rule.
  - **V017-STATE-BUILDS**: a Position ID is given when the ID records a game, and the `MatchState` builds with the settings and game number (the Crawford rule for a Crawford flag, a centred cube at 1 in the Crawford game, the cube within the maximum, a game number of at least 0).
  - **V018-FIELD-RANGES** (encoding): a match length and scores up to 32767, a cube up to 32768; a Position ID up to 15 checkers a side (`InvalidPositionIdError`).
- **Immutability.** The ID types are `NewType`s; the field type is frozen and slotted; the functions return new values. **Follows:** PY301, PY105. **Avoids:** PZ206, PZ214.

## Testing Strategy

**Unit Test Scenarios**

- **U001-ERRORS**: `InvalidPositionIdError` and `InvalidMatchIdError` are `InvalidValueError`s, `ValueError`s and `EngineError`s (F001).
- **U002-POSITION-ID-START**: the standard start, with either side on roll, encodes to `4HPwATDgc/ABMA` and decodes back (F002, F003, E001).
- **U003-POSITION-ID-ASYMMETRIC**: White's 3-1 opening (8/5 6/5) with Black on roll encodes to `sGfwATDgc/ABMA` and decodes back; with White on roll the halves swap (`4HPwATCwZ/ABMA`) (F010, S007, Q002).
- **U004-POSITION-ID-HAND-VECTORS**: every checker off (`AAAAAAAAAAAAAA`), a lone White checker on the bar with White on roll (`AAAAAAAAAgAAAA`) and with Black on roll (`AAAAAQAAAAAAAA`), and a one-checker variant (`AACAAAAAAgAAAA`) (E002, E003).
- **U005-POSITION-ID-IS-THE-KEY**: for the start and the asymmetric vector, the decoded bytes are `position_key` padded to 10 bytes (Z203).
- **U006-POSITION-ID-REFUSALS**: parametrised, each with its message: 13 and 15 characters, the empty string, `==` padding, a URL-safe `-`, a space, a non-ASCII letter, a last character `B` (padding bits), too many checkers (`//////////////`), a bit after the slots, a point held by both sides, and a standard ID read with a one-checker variant (V001 to V006, E005).
- **U007-POSITION-ID-LARGE-VARIANT**: a 16-checker variant's board raises on encoding (E004, V018).
- **U008-MATCH-ID-DOCUMENTED**: `QYkqASAAIAAA` decodes, with a Position ID and Black on roll, to a 9-point match at 2-4, White owning a 2-cube, Black to play 5-2, and encodes back (S004).
- **U009-MATCH-ID-HAND-VECTORS**: each derived by hand, decoded and encoded both ways: Black to roll in a 5-point match after White's 3-1 (`cAmgAAAAAAAA`, with `sGfwATDgc/ABMA`); a money session before Black rolls, with and without the Jacoby rule (`cAkAAAAAAAAA`, `cAkAAAAAAAAE`); White doubling (`MBmgAAAAAAAA`); White resigning a gammon after rolling 3-1 (`MMmlAAAAAAAA`); the Crawford game at 4-2 with Black on roll (`8AmgAEAAEAAA`); a new 5-point match (`MACgAAAAAAAA`); a finished game at 2-0 with Black on roll (`cAqgACAAAAAA`) (F004, F005, F008, E007, E008, E014).
- **U010-MATCH-ID-FIELDS**: one change at a time from a base state: each phase's game state, turn and offer fields; dice as rolled; the cube's value and owner (a centred cube at 2 included); White as player 0; the scores; the length; money (F008, E006).
- **U011-MATCH-ID-REFUSALS**: parametrised, each with its message: length and alphabet, unused bits, owner 2, game states 3, 4 and 5, a die of 7, a single die, no game with dice, an offer, a cube or player 1, two offers, a double with dice, an offer acted on by the player on roll, a turn acted on by the other player, a finished game with dice or an offer, the Jacoby bit in a match, both sides past the length, a missing Position ID (V007 to V017).
- **U012-MATCH-ID-SETTINGS**: default settings for a match and for money; given settings kept; a length or a Jacoby rule that disagrees, a Crawford flag without the rule, a cube in the Crawford game and a cube above the maximum are refused; a Position ID given with no game is checked (F006, E016, E017).
- **U013-MATCH-ID-RANGES**: a length and scores of 32767 and a cube of 32768 encode and decode; 32768 points and a cube of 65536 raise (V018, E015).
- **U014-WHAT-IS-LOST**: the documented losses, each pinned: a forfeited match (with and without a game) decodes as `GAME_OVER`; the game-over state after a side first reaches `length - 1` decodes as post-Crawford; a match won by the leader of a post-Crawford game decodes with no status; a one-point match infers no post-Crawford status; the game number defaults to 0 or 1 (M005, E009 to E013).
- **U015-PUBLIC-API**: the new names are exported from `backgammon_engine`; `__all__` lists exactly the modules' public names; the doctests run (F009, N004).

**Property Test Scenarios** (Hypothesis)

- **U016-PROP-POSITION-ROUND-TRIP**: for any board of any variant (BG-7's `boards()`) and either side, the ID has 14 characters and decodes back to the board (S003).
- **U017-PROP-POSITION-STRINGS**: any random 14-character string, any valid ID with one character replaced, and every string one bit away from a valid ID either raises `InvalidPositionIdError` or encodes back to itself (S003, Q005).
- **U018-PROP-MATCH-ROUND-TRIP**: any representable state (L007) encodes to 12 characters and decodes back, with its Position ID, settings and game number (S003, M005).
- **U019-PROP-MATCH-STRINGS**: any Match ID built from random field values, and every string one bit away from a valid Match ID, either raises `InvalidMatchIdError` (or `InvalidPositionIdError`) or encodes back to itself, its state's Position ID included (S003, Q005).
- **U020-PROP-MACHINE-STATES**: in BG-12's state machine, every state reached during a game round-trips exactly, and every state between games or at the end round-trips except for its Crawford status, its phase and its winner (M005).

**Integration Test Scenarios**

- **I001-GOLDEN-POSITION-IDS**: every golden's `position_id` equals the engine's encoding of its board with its roller on roll, and decodes back to its board (S006).
- **I002-GRAPH-FIXTURE-POSITION-IDS**: the regenerated `play-graphs.json` is what the exporter writes now, and each fixture's ID is its golden's (S006).
- **I003-BACKEND-GATES**: `make test-backend` passes with 100% engine branch coverage; `HYPOTHESIS_PROFILE=ci make test-backend` is timed after the change, back to back, and compared with the two runs before it (S008, S010).
- **I004-DOCS-BUILD**: `make docs` renders the new page and the `codecs` API page with warnings as errors (S009).
- **I005-FULL-CHECK**: `make check`, `make docs`, `make bench` and `uv run pre-commit run --files <changed files>` pass.

**Test Data Requirements**

- **T001-HAND-DERIVED-VECTORS**: the positions and states of U002 to U004 and U008 to U010, each with its ID worked out by hand (bits, bytes, base64), the derivation written next to it.
- **T002-STRATEGIES**: `representable_states()`, `match_id_fields()` and `position_id_texts()` (L007), built on BG-7's `boards()` and `variants()`.
- **T003-GOLDEN-POSITION-IDS**: the 61 `position_id` fields and the 10 of the graph fixtures.

## Risk Assessment

- **R001-SIDE-ORDER-EVIDENCE**: the side order is confirmed by reasoning about GNU Backgammon's encoding and by widely quoted IDs (Q002), not by running GNU Backgammon, whose documentation is not in the repository either. Impact high (every Position ID), probability low. Mitigation: the derivation is recorded so a reviewer can redo it; the order lives in one place (`keys.py`) and the codec's properties fail at once if the decoder disagrees with it; a manual check takes a minute once GNU Backgammon is installed with the owner's approval (`set board sGfwATDgc/ABMA`: the side on roll keeps the starting position, the other has made its 5-point).
- **R002-JACOBY-BIT**: GNU Backgammon added the Jacoby flag after its documented 66-bit layout, and its polarity is taken from its backward-compatible reading (Q010). Impact low (money sessions without the Jacoby rule), probability medium. Mitigation: the documented example and every match ID are unaffected; the choice is one constant; a manual check (`set jacoby off`, a new money game, the Match ID ends in `E`) settles it.
- **R003-STRICT-DECODING-REFUSES-GNUBG-IDS**: GNU Backgammon can write IDs the decoder refuses: finished games ended by a resignation or a drop, a game not yet started with player 1 on roll, a match ID with the Jacoby bit set. Impact low (none of them is a position in play), probability medium. Mitigation: each refusal explains itself (Q005, Q009); the decoder accepts every state of a game in progress that the engine can hold.
- **R004-CRAWFORD-HISTORY**: two reachable states between games and at the end do not round-trip (M005). Impact low (the event log, not the IDs, is the source of truth, ADR-004), probability certain. Mitigation: documented, pinned by U014, and the same inference as GNU Backgammon, so both read an ID alike.
- **R005-CI-TIME**: four properties and a new machine invariant. Impact low, probability low. Mitigation: cheap strategies, the machine's examples reused, the cost measured back to back (Q014).
- **R006-FIXTURE-CHURN**: a hand-edited golden file gains a derived field. Impact low. Mitigation: the field is checked against the engine, so it cannot drift; a new golden without it still loads, and the test names the value to add.

## Open Questions

Every question below has been decided for this ticket; the decisions are recorded so that M2 and M3 can rely on them.

### Q001-MODULE-AND-NAMES
**Question:** Where do the codecs live, and what are they called?

**Decision:** one module, `backgammon_engine/codecs.py`, as the ticket names, with `PositionId` and `MatchId` (`NewType`s of `str`) and four functions: `encode_position_id(board, side)`, `decode_position_id(position_id, side, variant=STANDARD)`, `encode_match_id(state)` and `decode_match_id(match_id, position_id=None, *, settings=None, game_number=None)`. The key stays in `keys.py`.

**Rationale:** `encode_`/`decode_` pairs make each round trip read as what it is, and `encode_position_id(board, side)` mirrors `position_key(board, side)`. The module name shadows nothing inside the package, since its imports are absolute, and ruff's builtin-shadowing rules are not enabled. One module keeps the two formats, which share an alphabet and a packing, together (Y107).

**Impact:** callers import everything from `backgammon_engine`.

### Q002-POSITION-KEY-SIDE-ORDER
**Question:** BG-8's key writes the side not on roll first (BG-8 Q006); the symmetric start cannot confirm it. Is the order right?

**Decision:** yes, the order is right, and `keys.py` does not change. Checked against an asymmetric position derived by hand: White has played the opening 3-1 as 8/5 6/5 and Black is on roll.
- White, not on roll, comes first: points 1 to 4 empty (`0000`), point 5 with two checkers (`110`), point 6 with four (`11110`), point 7 empty (`0`), point 8 with two (`110`), points 9 to 12 empty (`0000`), point 13 with five (`111110`), points 14 to 23 empty (ten `0`s), point 24 with two (`110`), the bar empty (`0`): 40 bits, bits 4, 5, 7 to 10, 13, 14, 20 to 24, 36 and 37 set.
- Packed from the lowest bit of the first byte: `b0 67 f0 01 30`. Black, on roll, has the starting layout: `e0 73 f0 01 30`, as in BG-8's start key.
- Base64 of `b0 67 f0 | 01 30 e0 | 73 f0 01 | 30`: `101100 000110 011111 110000` is `sGfw`, `000000 010011 000011 100000` is `ATDg`, `011100 111111 000000 000001` is `c/AB`, and `001100 00` is `MA`: **`sGfwATDgc/ABMA`**.
- The other order, Black first, would give `e0 73 f0 01 30 b0 67 f0 01 30`: **`4HPwATCwZ/ABMA`**.

GNU Backgammon writes its board array in order, `anBoard[0]` then `anBoard[1]`, and in that array index 1 is the side on roll: its move generator moves the checkers of `anBoard[1]` and hits those of `anBoard[0]`. Its Position IDs therefore start with the side not on roll, which gives `sGfwATDgc/ABMA`. IDs quoted for replies to an opening move, such as `sGfwATDgc/ABMA` after 3-1 and `mGfwATDgc/ABMA` after 4-2 played 8/4 6/4, end with the starting layout's half, which only this order produces: the side to reply is on roll and has not moved.

**Rationale:** the asymmetric vector separates the two orders, which the start cannot. GNU Backgammon's documentation is not in the repository and web research was not allowed, so the derivation is written out in full for a reviewer to redo; the evidence is GNU Backgammon's encoding of its own board array, as recalled, and the IDs in circulation (R001).

**Impact:** U003 pins both orders' strings; the move-rules page now says the order is confirmed; a manual check with GNU Backgammon is listed under R001.

### Q003-WHITE-IS-PLAYER-0
**Question:** The Match ID names players 0 and 1; the engine names White and Black. Which is which?

**Decision:** White is player 0 and Black is player 1: the first score is White's, an owner of 0 is White, and a player on roll of 0 is White.

**Rationale:** it follows the engine's own order (the `Side` enum, `Score(white, black)`, and `StartGame`'s opening dice, White's first). GNU Backgammon's default seats put its user at index 1, so a position pasted from a game against GNU Backgammon has the user as Black; the Position ID does not depend on the choice, since it is relative to the side on roll.

**Impact:** documented in the field table (M003, M004) and on the page.

### Q004-POSITION-IDS-OF-OTHER-VARIANTS
**Question:** Keys are shorter for variants with fewer checkers, and longer with more. What is their Position ID?

**Decision:** the key padded with zero bytes to 10 bytes, so every Position ID has 14 characters; decoding takes the variant (standard by default), since the borne-off checkers are implied by its count. A variant with more than 15 checkers a side raises `InvalidPositionIdError` on encoding.

**Rationale:** 80 bits hold 50 slot separators and 30 checkers; GNU Backgammon's own small variants (Hypergammon) use the same 10 bytes, with zero padding. Only standard backgammon is registered, but the test-only variants with 1 to 15 checkers must round-trip, as every engine property draws them.

**Impact:** the round-trip property draws BG-7's variants; the machine's small variants round-trip too.

### Q005-STRICT-DECODING
**Question:** Should the decoders accept near-misses (padding, whitespace, non-zero padding bits, fields that do not apply) and normalise them?

**Decision:** no. Each decoder accepts exactly the strings its encoder can produce, and refuses every other one with a message that says what is wrong.

**Rationale:** the ticket's second round trip, "decoding then encoding gives back the same string", then holds for every accepted string, and a property can check it over random and mutated strings. An ID stored from M3 on then names exactly one state. Callers that read user input can trim it first; normalising silently would hide mistakes. The price is that some IDs GNU Backgammon writes outside a game in progress are refused (R003).

**Impact:** U006, U011, U017 and U019.

### Q006-WHAT-DECODING-NEEDS
**Question:** A Match ID has no board and no settings beyond its length. What does `decode_match_id` take?

**Decision:** the Match ID; the Position ID, required when the Match ID records a game (game state 1 or 2) and decoded with the side on roll it names; `settings`, the match's `MatchSettings`, which must agree with the ID's length and Jacoby flag and supply the Crawford rule, the maximum cube and the variant; and `game_number`. Without settings, the decoder uses the ID's length and Jacoby flag, the Crawford rule in a match (none in a money session), a maximum cube of 64 and standard backgammon. Without a game number, it uses 1 when the ID records a game and 0 otherwise. A Position ID given with a Match ID that records no game is checked but not used.

**Rationale:** the Match ID gives the side on roll, which the Position ID needs, so one function decodes both. Taking `MatchSettings` rather than three loose arguments avoids a data clump (Z107) and makes the round trip literal: `decode_match_id(encode_match_id(s), position_id, settings=s.settings, game_number=s.game_number) == s`. The defaults are GNU Backgammon's (the Crawford rule on) and the engine's (`DEFAULT_MAX_CUBE`, standard backgammon).

**Impact:** U012; the page lists what each argument supplies.

### Q007-PHASES-AND-GAME-STATES
**Question:** How do the six phases map to the Match ID's game state, turn, offer fields and dice?

**Decision:** M004's table. The four in-game phases are game state 1 ("playing"), told apart by the offers and the dice: a double offered is `CUBE_OFFERED`, a resignation offered `RESIGN_OFFERED` (with the dice if it was offered after rolling), otherwise dice mean `AWAITING_PLAY` and none `TURN_START`. While an offer is pending, the player on roll is the side that offered and the turn bit names its opponent, who answers. A state with a finished game is game state 2; a state without a game is game state 0, with the cube centred at 1, player 0 on roll and to act, no offer and no dice.

**Rationale:** these are the meanings GNU Backgammon's manual gives its fields: the double and resignation are offered by the player on roll and answered by the player whose turn it is, and the dice are 0 until rolled. Fixed values in the fields that do not apply give each state exactly one ID (Q005).

**Impact:** U009 and U010 cover every row; V013 to V015 refuse the combinations no state produces.

### Q008-CRAWFORD-STATUS
**Question:** The Match ID has a Crawford flag but no post-Crawford flag, and no Crawford rule. How is `CrawfordStatus` mapped?

**Decision:** the flag is set exactly when the status is `CRAWFORD`. Decoding gives `CRAWFORD` when the flag is set, `POST_CRAWFORD` when it is not, the settings use the Crawford rule, the length is at least 2 and a side has exactly `length - 1` points, and `NONE` otherwise (L006). This is the inference GNU Backgammon makes when it reads a Match ID.

**Rationale:** during a game the inference is always right for the states the decider produces (M005). Between games, right after a side first reaches `length - 1`, the next game will be the Crawford game and the state's status is still `NONE`, while after a post-Crawford game with the same score it is `POST_CRAWFORD`; the format cannot tell the two apart. Following GNU Backgammon means both programs read the same ID the same way. At the end of a match won by the leader in a post-Crawford game, the trailer may be below `length - 1` and the status reads `NONE`. One-point matches start both sides at `length - 1`, so no status is inferred below a length of 2.

**Impact:** U014 pins the two lossy cases and the one-point match; the page explains them.

### Q009-FINISHED-GAMES-MATCHES-AND-FORFEITS
**Question:** GNU Backgammon has game states for a game won, resigned or dropped, and none for a match won or forfeited. How are `GAME_OVER` and `MATCH_OVER` mapped?

**Decision:** a state with a finished game encodes as game state 2, however the game ended; one without a game as game state 0. Decoding game state 2 gives `MATCH_OVER` when the match has a length and one side has reached it (that side wins), `GAME_OVER` otherwise; both sides at or past the length is refused. Game states 3 (resigned) and 4 (dropped) are refused on decoding, with the reason. A forfeit is not in the format: a forfeited match encodes as its last game, or as no game, and decodes as `GAME_OVER`.

**Rationale:** `MatchState` keeps the last game but not how it ended (BG-12 Q006), so it cannot produce game states 3 or 4, and accepting them would break the string round trip (Q005). GNU Backgammon shows a finished match as a finished game whose winner has reached the length. Adding "how the game ended" or "forfeited" to the state for a format's sake would change BG-12's model (out of scope), and the event log already records both (ADR-004).

**Impact:** U009 (game state 2), U011 (3, 4 refused), U014 (forfeits); the page's table of what is lost.

### Q010-JACOBY-BIT
**Question:** Does the Match ID carry the Jacoby rule, and how?

**Decision:** yes, in bit 66, the first bit after the 66 documented ones, set when a money session does **not** use the Jacoby rule. It is clear in every match, and decoding refuses it set in a match.

**Rationale:** GNU Backgammon's manual documents 66 bits; GNU Backgammon later used the next bit for the Jacoby rule, written so that the older IDs, whose padding is zero, read as its default, the rule in use. With that polarity, every match ID and every money ID with the Jacoby rule are identical to the documented 66-bit layout, the documented example included, and only a money session without the rule differs (`cAkAAAAAAAAE` instead of `cAkAAAAAAAAA`). The polarity is recalled, not checked (R002). A match cannot use the rule (BG-7 Q006), so the bit has no meaning there.

**Impact:** money settings round-trip without being passed in; U009 pins both money vectors.

### Q011-ENCODING-IS-TOTAL
**Question:** Should `encode_match_id` refuse the states that do not round-trip?

**Decision:** no. Every state encodes, as faithfully as the fields allow; only values outside the fields raise `InvalidMatchIdError`: a length or score above 32767, a cube above 32768 (V018). M005 lists what decoding gives back.

**Rationale:** exporting the position of a finished or forfeited match for analysis is useful, and refusing would push every caller into special cases. The limits are the format's, far above anything the engine produces (the maximum cube is 64 by default).

**Impact:** U013 and U014.

### Q012-ERRORS
**Question:** Which errors do the codecs raise?

**Decision:** two new classes under `InvalidValueError`: `InvalidPositionIdError` and `InvalidMatchIdError`, raised for strings that are not valid IDs and for values the formats cannot hold. An `InvalidBoardError` or `InvalidStateError` raised while building the decoded value is re-raised as the codec's error, quoting the ID, chained with `from`. `decode_match_id` lets the `InvalidPositionIdError` of a bad Position ID through, so the caller learns which ID is wrong. Settings passed in are the caller's, already valid.

**Rationale:** one class per format lets an API map each to a clear error; both are `ValueError`s, so BG-19's Pydantic validators report them as validation errors (BG-7 Q009). The same class for encoding and decoding keeps the hierarchy small: in both cases the ID does not exist.

**Impact:** U001, U006, U011; the vocabulary page's hierarchy diagram.

### Q013-FIXTURE-POSITION-IDS
**Question:** How do the golden fixtures carry their Position ID, and the graph fixtures?

**Decision:** an optional fixture field, `position_id`, the ID of `checkers` with `dice.roller` on roll, placed after `dice`. Every golden carries it; the loader reads it as `str | None` and a test requires it, equal to the engine's encoding and decoding back to the board. The graph exporter writes it too, from the encoder, so the regenerated `play-graphs.json` carries it and its drift test covers it.

**Rationale:** BG-8 deferred the field to this ticket, and the contracts rules ask for new fields to be optional (format version 1 stays). Reading it as optional lets a new golden load, so the test can say which ID to paste instead of the loader failing at collection. The graph fixtures are exports of golden positions: carrying the same ID lets the frontend key fixtures by position.

**Impact:** both fixture files change; `contracts/README.md` documents the field and how to fill it in.

### Q014-TEST-BUDGET
**Question:** How large are the new properties, and what may they cost in CI?

**Decision:** the four properties that decode one value or one string per example (both value round trips, random and one-character-changed Position IDs, Match IDs with random fields) run a quarter of the active profile's examples, at least 100: 100 locally, 500 in CI, 25,000 at night. The two tests that decode every string one bit away from a valid ID (84 or 72 decodings per example) run a twentieth, at least 10: 10, 100 and 5,000. The state machine gains one invariant, which reuses its examples (100 in CI, of 100 steps each) instead of a new stateful run. The goldens' IDs are checked once each. The CI cost is measured back to back with the two baseline runs and recorded in the plan's log.

**Rationale:** the codecs cost a few microseconds; drawing boards and states costs far more. At the full profile the six properties took about 16 s in CI with coverage, mostly in Hypothesis's generation; scaled, they take about 4 s. Trying every one-bit neighbour of an ID is what makes the strictness property strong: a single random flip lands on a given field's bit about once in 72 draws, and a decoder that forgot to check the turn bit survived three local runs that way, while every-flip tests caught it in each run. The machine's reachable states (Crawford sequences, offers after rolling, finished matches) are the most realistic examples there are, and checking them costs one encoding and one decoding per step, within the machine's run-to-run noise.

**Impact:** N006, I003; the measured numbers are in the plan's log.

### Q015-DOCS-PAGE
**Question:** Where are the IDs documented?

**Decision:** a new page, `.knowledge/01-game-domain/06-position-and-match-ids.md`: what the IDs are for, the Position ID's layout with a worked decoding of `sGfwATDgc/ABMA`, the Match ID's fields with a worked decoding of `QYkqASAAIAAA`, the mapping to the match state, what the Match ID cannot hold, what decoding needs, the errors, the fixtures and the tests. The chapter and master indexes list it, the vocabulary page's error diagram includes the two errors, and the move-rules page links to it.

**Rationale:** one topic per page (AGENTS.md), mirrored into the docs site without configuration. A worked example lets a reader check an ID by hand.

**Impact:** the docs site gains the page; `make docs` builds it with warnings as errors.
