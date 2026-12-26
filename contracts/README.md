# Contracts

Data that both halves of the platform read: the Python backend and the TypeScript frontend. Nothing here is code; everything is a file that pytest and Vitest load and check (ADR-006, and `.claude/rules/contracts.md`).

| Path | What it holds | Who writes it |
|---|---|---|
| `fixtures/golden-positions.json` | The golden positions of move generation: positions, rolls and every legal play, checked by hand (BG-8), with their GNU Backgammon Position IDs (BG-11) | Edited by hand, with the behaviour it pins down; a test checks each Position ID against the engine |
| `fixtures/play-graphs.json` | The legal-move graphs of ten golden positions: every node, edge and play, with their ids (BG-10), and the positions' Position IDs (BG-11) | Generated from the goldens and the engine by `uv run python backend/engine/tests/graph_fixtures.py`; never edited by hand |
| `fixtures/protocol-messages.json` | Examples of every WebSocket message, match event, decision kind and REST body of the wire protocol, the Bot API's included, each naming its schema (BG-19, BG-50) | Generated from engine scenarios and the protocol's mappers by `PYTHONPATH=backend/engine/tests uv run python backend/protocol/tests/protocol_fixtures.py`; never edited by hand |
| `openapi.json` | The wire contract: the REST API's OpenAPI document, with every schema of the wire protocol (the WebSocket unions included) in its components (BG-25) | Exported by the server's `export-contracts` command, through `make gen-types`, which then generates the TypeScript client in `frontend/src/shared/api/generated/` from it; never edited by hand. `make check-types` and CI's "Contract drift" job fail when it differs from what the sources export |

Other fixtures (notation, event streams) join `fixtures/` with the tickets that produce them.

## Rules

- **A fixture changes only together with the behaviour it pins down.** A golden that disagrees with the code is either a bug in the code or a mistake in the golden: work out which by hand before changing either.
- **A generated fixture is never edited by hand.** A test fails when it no longer matches the code that generates it; check that the change is intended, regenerate the file and review its diff.
- **The format is versioned.** New fields are added as optional fields of the current version; anything that would break a reader (a renamed or removed field, a changed meaning) bumps `version`.
- **Readers ignore fields they do not know**, so optional fields can be added without touching them.

## Board fixture format, version 1

A board fixture file is one JSON object. The frontend's board-fixture parser (BG-14) reads the header and the board fields of every fixture; the engine's tests also read the golden fields, and the graph fields are for the frontend's move-input tests (M2).

### The file

| Field | Type | Meaning |
|---|---|---|
| `format` | string | Always `"backgammon-board-fixtures"` |
| `version` | integer | Always `1` |
| `note` | string | Why the file exists; readers ignore it |
| `rules` | object | Golden files only: every rule tag used by the fixtures, with the rule it names in one sentence |
| `fixtures` | array | At least one fixture |

### A fixture

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Kebab-case, unique in the file: `opening-6-5` |
| `description` | string | What the fixture shows; for a golden, also why its plays are the legal ones |
| `checkers` | object | `white` and `black`: 26 counts each, indexed by that side's own pip numbers (0 = borne off, 1 to 24 = its points, 25 = its bar). White's point `p` is Black's point `25 - p`, and no point holds checkers of both sides |
| `dice` | object, optional | `roller`: `"white"` or `"black"`, the side to move; `values`: the two dice, 1 to 6, in the order rolled. Absent: no dice on the board |
| `position_id` | string, optional | GNU Backgammon's Position ID of `checkers` with `dice.roller` on roll: 14 base64 characters, such as `4HPwATDgc/ABMA` for the starting position (BG-11). Golden and graph fixtures carry it, and the engine's tests check it |
| `cube` | object, optional | `value`: a power of two; `owner`: `"center"`, `"white"` or `"black"`. Absent: centred at 1 |
| `rules` | array of strings, optional | Golden fixtures: the rule tags the fixture pins down, each declared in the file's `rules` |
| `plays` | array, optional | Golden fixtures: every legal play of the roll, in any order (see below) |
| `graph` | object, optional | Graph fixtures: the legal-move graph of the roll (see [Legal-move graphs](#legal-move-graphs)) |

### Plays

A play is an array of checker moves; the empty play, for a roll with no legal move, is `[]`. A move is a pair `[from, to]` in the roller's own numbering, with the same slot numbers as `checkers`: `25` is the bar and `0` is off. Each move uses one die, so a checker that uses both dice appears twice (`[[24, 18], [18, 13]]`), and the moves come in an order in which they can be played. The die and the hit are not written: they follow from the board.

Two plays are the same play when they end in the same position, so a golden lists each final position once. Generators are compared by final positions, not by the way a play is written (spec BG-8, Q009).

### Example

```json
{
  "format": "backgammon-board-fixtures",
  "version": 1,
  "note": "One golden, for the example.",
  "rules": {
    "hit": "A checker that lands on a single opposing checker sends it to the bar."
  },
  "fixtures": [
    {
      "id": "hit-twice-or-once",
      "description": "Black has blots on White's 10 and 5 points: 13/10*/5* hits both, 13/8/5* only one.",
      "rules": ["hit"],
      "checkers": {
        "white": [0, 14, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        "black": [0, 0, 0, 4, 4, 0, 5, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0]
      },
      "dice": { "roller": "white", "values": [5, 3] },
      "position_id": "vOcDCAL/PwAEAA",
      "plays": [
        [[13, 8], [8, 5]],
        [[13, 10], [10, 5]]
      ]
    }
  ]
}
```

## Legal-move graphs

`fixtures/play-graphs.json` is a board fixture file whose fixtures are ten golden positions, each with its golden's `position_id` and the legal-move graph of its roll in `graph`, as the engine's `play_graph()` builds it (ADR-003). The frontend walks graphs like these: the legal destinations of a checker are the outgoing edges of the current node, undo returns to the previous node, and reaching a leaf gives the play id to submit. Each fixture's description says what its graph shows: move orders meeting in one node, a double, hits, Black's numbering, a pruned move, a single die, a lost die, a forced play in several orders, a leaf reached at two depths, and a roll with no move.

| Field | Type | Meaning |
|---|---|---|
| `nodes` | array | Every node, in id order: the root (id 0) first, then the other nodes that are not leaves, then the leaves in play order |
| `nodes[].id` | integer | The node's id: its index in `nodes` |
| `nodes[].dice_left` | array of integers | The dice still to play, the higher first; a double repeats its number. `[]` at a leaf |
| `nodes[].play_id` | integer or `null` | At a leaf, the id of its play in `plays`; `null` elsewhere |
| `nodes[].edges` | array | The node's legal moves, in decreasing order of `from`, then `die`; `[]` at a leaf |
| `nodes[].edges[].from`, `.to` | integers | The checker move, in the roller's numbering, as in `checkers`: `25` is the bar and `0` is off |
| `nodes[].edges[].die` | integer | The die the move uses; when bearing off, it can be higher than the distance |
| `nodes[].edges[].hit` | boolean | Whether the move hits a blot |
| `nodes[].edges[].target` | integer | The id of the node the move leads to, always higher than the node's own |
| `plays` | array | The legal plays, in play-id order: exactly what the engine's `legal_plays()` returns |
| `plays[].id` | integer | The play id: what a client submits in `submit_play` |
| `plays[].moves` | array | The play's canonical moves, each `{ "from", "to", "die", "hit" }`; `[]` for the empty play |

Readers can rely on the graph's structure, which the engine checks when it builds one:

- every path from the root ends in a leaf, and every node is on such a path: there is no dead end;
- every order in which the moves of a legal play can be entered is a path to that play's leaf, and nothing else is a path;
- two orders that reach the same position with the same dice left meet in the same node;
- a roll with no legal move gives a single node, the root, which is the leaf of play 0, the empty play.

A small graph, from the golden `maximum-dice-avoid-the-dead-end` (13/7 is legal but leaves no 5 to play, so it is not an edge):

```json
{
  "nodes": [
    {
      "id": 0,
      "dice_left": [6, 5],
      "play_id": null,
      "edges": [
        { "from": 13, "to": 8, "die": 5, "hit": false, "target": 1 },
        { "from": 9, "to": 3, "die": 6, "hit": false, "target": 2 }
      ]
    },
    {
      "id": 1,
      "dice_left": [6],
      "play_id": null,
      "edges": [{ "from": 9, "to": 3, "die": 6, "hit": false, "target": 3 }]
    },
    {
      "id": 2,
      "dice_left": [5],
      "play_id": null,
      "edges": [{ "from": 13, "to": 8, "die": 5, "hit": false, "target": 3 }]
    },
    { "id": 3, "dice_left": [], "play_id": 0, "edges": [] }
  ],
  "plays": [
    {
      "id": 0,
      "moves": [
        { "from": 13, "to": 8, "die": 5, "hit": false },
        { "from": 9, "to": 3, "die": 6, "hit": false }
      ]
    }
  ]
}
```

### Regenerating the graphs

The file is generated, never edited by hand. When a change to the engine changes a graph, `uv run pytest backend/engine/tests/test_graph_fixtures.py` fails; check that the change is intended, then write the file again from the repository root and review its diff:

```bash
uv run python backend/engine/tests/graph_fixtures.py
```

To export another golden, add its id, with a sentence on what its graph shows, to `EXPORTED` in `backend/engine/tests/graph_fixtures.py`. The shape mirrors the engine's `PlayGraph`, and the protocol package adopts it unchanged as its `PlayGraphView` (BG-19): a test checks that every graph of this file validates as a protocol graph and equals what the protocol's mapper writes for its golden, so this file, its exporter, this section and the wire change together.

## The golden positions

`fixtures/golden-positions.json` holds 61 goldens: eight from the opening position (seven rolls, two of them doubles, and one for Black), and small positions for every rule of move generation: moves, hits and closed points, entering from the bar, the maximum number of dice, the higher die, doubles, and bearing off. The game-domain page on move rules (`.knowledge/01-game-domain/02-move-rules.md`) lists every rule with its goldens.

The positions are kept small so a person can check them: the side to move keeps its spare checkers on its ace point, where they cannot move while a checker is outside its home board, or in its tray when it is bearing off.

Every golden carries its `position_id`, the Position ID of its board with its roller on roll, so a position can be opened in GNU Backgammon (`set board <position_id>`) or named in a test. The game-domain page on Position and Match IDs (`.knowledge/01-game-domain/06-position-and-match-ids.md`) explains the format.

### Adding a golden

1. Pick the rule to pin down and a small position for it; give it a kebab-case id and the rule tags it covers.
2. Work out every legal play by hand: list the legal moves of each die from each position reached, in both orders of a non-double, keep the plays that use the most dice (and the higher die when only one die can be used), and write each final position once. Put the reasoning in the description.
3. Add the fixture and run `uv run pytest backend/engine/tests/test_goldens.py`. The suite checks the file's shape and compares every generator with the expected plays.
4. If a generator disagrees, redo the reasoning by hand before deciding which side is wrong.
5. Add `"position_id"` after `dice`: the suite's Position ID test fails until it is there, and its message gives the ID to write.

## Protocol message fixtures

`fixtures/protocol-messages.json` holds examples of the wire protocol defined by `backgammon_protocol` (BG-19): every client message, every server message, every match event, every decision kind, a snapshot, a legal-move graph, every REST body, and the Bot API's messages and bodies (BG-50). They come from five scenarios played through the engine's decider and written by the protocol's mappers, so each is a message the server can send: a 5-point match between a guest and the Random bot, a money session in hot-seat with a dropped double, a turn that passes on the bar, and a forfeit. The first of them is also recorded whole, as the replay of a finished match, with its final snapshot and a page of its guest's history (BG-45), and a page of the same replay with the network's analysis on its frames (BG-64; the numbers of the two frames that are not an exact result are illustrative: the protocol package has no network): the frontend's replay tests serve them through MSW, and an outside bot's mat ch agains that the Random bot's state. Five more show what the bots say (BG-66): an `event` with a Claude `comment`, with a network bot's `analysis` line and with a seat's `notice`, a `snapshot` with its recent commentary, and a replay page whose frames carry commentary (`event-with-comment`, `event-with-analysis`, `event-with-notice`, `snapshot-with-commentary`, `match-replay-commented`). The "Wire protocol" chapter of the knowledge base (`.knowledge/02-protocol/`) describes the messages.

### The file

| Field | Type | Meaning |
|---|---|---|
| `format` | string | Always `"backgammon-protocol-fixtures"` |
| `version` | integer | The version of this file's format: `1` |
| `protocol_version` | integer | The protocol version the messages belong to: `2` |
| `note` | string | Why the file exists; readers ignore it |
| `fixtures` | array | The examples |
| `fixtures[].id` | string | Kebab-case, unique in the file: `decision-play` |
| `fixtures[].description` | string | What the example shows |
| `fixtures[].schema` | string | The schema `value` validates against, as the exported JSON Schema names it: `ClientMessage`, `ServerMessage`, `CreateMatchRequest`, `MatchSnapshot`, `MatchReplay`, `MatchHistory`, `UserView`, `HealthResponse`, `ErrorResponse`, or the Bot API's `CommandMessage`, `BotClientMessage`, `BotServerMessage`, `BotDecisions` and `BotMatchRequest` |
| `fixtures[].value` | object | The message or body, exactly as it travels |

pytest reads every value with the protocol's models and checks that it writes back to the same JSON; Vitest reads them with the generated Zod schemas, chosen by `schema`, and checks that nothing is lost (BG-25, `frontend/src/shared/api/protocol-fixtures.test.ts`). A test also checks that the file holds every message type, event, decision kind and body.

### Regenerating the protocol fixtures

The file is generated, never edited by hand. When a change to the engine or to the protocol changes a message, the protocol's fixture test fails: check that the change is intended (a breaking change to a message bumps `PROTOCOL_VERSION`), then write the file again from the repository root and review its diff:

```bash
PYTHONPATH=backend/engine/tests uv run python backend/protocol/tests/protocol_fixtures.py
```

The engine's tests folder provides the match builders and the renderer the generator shares with the graph fixtures.
