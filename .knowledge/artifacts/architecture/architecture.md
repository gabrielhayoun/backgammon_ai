# Architecture Overview

This page is the map of the backgammon platform: what it is for, the parts it is made of, how a turn flows through them, how it runs, and the qualities it must keep. The reasons behind each choice are in the ADRs listed at the end.

## System context and goals

The platform lets people and AIs play backgammon against each other.

- **People** play in the browser, straight away, as guests: there are no accounts. A guest's session cookie is the key to the history and the replays of its own matches, and its themes stay in the browser ([ADR-010](ADR-010-guest-only-identity.md)). People play the built-in bots, or each other on one device (hot-seat), never online.
- **Built-in AIs** run inside the server, on a ladder from a random bot through a heuristic bot, PubEval and n-ply search up to a TD-Gammon network trained by self-play.
- **External AIs** take a seat from outside: bots written with the Python SDK and LLM clients such as Claude Code or Claude Desktop through the MCP server, with bot tokens that the operator issues, and an in-app Claude opponent that calls the Anthropic API.

Version 1 plays full matches: the doubling cube, gammons and backgammons, matches to N points with the Crawford rule, and money games with an optional Jacoby rule.

### Goals

- **Correct rules, decided by the server.** There is one rules engine, and clients never decide what is legal.
- **One seat contract.** Browsers, in-process bots, external bots and LLMs act through the same commands and receive the same events.
- **Fair, smooth real-time play.** Moving checkers feels instant, reconnects are reliable, and no restart can re-roll the dice.
- **A polished, accessible, themeable interface,** playable with a mouse, by touch, or with the keyboard alone.
- **Code that shows how it is built:** enforced layers, strict typing, tests written first, and documentation built with the code.
- **Free to run.** Docker Compose locally, and a public deployment only if a fully free host exists.

### External integrations

- The Anthropic API, for the Claude opponent: three catalogue bots, one per model (BG-65). It is optional: without an API key the bots are hidden.
- MCP clients such as Claude Code and Claude Desktop, through `backgammon_mcp`.
- GitHub Actions for CI, switched off for now. GitHub Pages can host the documentation site, but it is not used: the site is built and read locally ([ADR-015](ADR-015-docs-stack.md)). The repository is public since 2026-12-29, so publishing it would cost nothing.

### Out of scope for version 1

- Variants such as Nackgammon or Hypergammon. The engine treats variants as data, so they can be added later.
- Beavers and raccoons: the cube supports offer, take and drop.
- More than one server instance.
- Online play between people, and user accounts, which the owner dropped on 2026-12-24 ([ADR-010](ADR-010-guest-only-identity.md)).

## Component overview

```mermaid
flowchart TB
    subgraph clients ["Clients"]
        browser["frontend: React app in the browser"]
        sdkbot["External bot built on sdk/python"]
        mcp["sdk/mcp: MCP server over stdio"]
    end
    llm["LLM client such as Claude Code"]

    subgraph server ["backgammon_server: one process"]
        api["api: REST and WebSocket"]
        application["application: use cases and MatchSession actors"]
        infrastructure["infrastructure: database, auth, agent pool"]
    end

    subgraph libraries ["Libraries loaded by the server"]
        protocol["backgammon_protocol: wire contract"]
        ai["backgammon_ai: bots, search, Claude opponent"]
        engine["backgammon_engine: pure rules"]
    end

    training["backgammon_training: offline self-play"]
    postgres[("PostgreSQL")]
    anthropic["Anthropic API"]

    llm -->|MCP tools| mcp
    browser -->|REST and WebSocket| api
    sdkbot -->|REST long-poll or WebSocket| api
    mcp -->|REST long-poll| api
    api --> application
    api --> protocol
    infrastructure -.->|implements ports| application
    infrastructure --> postgres
    infrastructure --> ai
    application --> engine
    protocol --> engine
    ai --> engine
    ai -->|Claude opponent| anthropic
    training -->|trains the champion network| ai
```

| Component | Where | Responsibility |
|---|---|---|
| Frontend | `frontend/` | The React single-page app: board, game room, history and replays, themes, the AI arena. It walks the legal-move graph and holds no rules. |
| Server | `backend/server` (`backgammon_server`) | Use cases, one `MatchSession` actor per active match, REST and WebSocket delivery, persistence and auth adapters, the bot process pool. |
| Engine | `backend/engine` (`backgammon_engine`) | Pure rules: board, dice, cube, legal plays and the move graph, the match decider, GNU Backgammon codecs. No dependencies, no I/O. |
| Protocol | `backend/protocol` (`backgammon_protocol`) | Pydantic models for every REST body and WebSocket message, exported to `contracts/openapi.json`. |
| AI | `backend/ai` (`backgammon_ai`) | Policies from random to TD-Gammon, n-ply search, the TD network's inference (encoding, forward pass, model files and evaluator, in numpy: [ADR-013](ADR-013-numpy-td-training.md)), cube strategy, agents, the Claude opponent, the arena. |
| Training | `backend/training` (`backgammon_training`) | Offline TD(λ) self-play in numpy (the `backgammon-train` command, BG-54), then gating and promotion of a champion network (`backgammon-gate` and `backgammon-promote`, BG-55). Nothing imports it, and it is never deployed. |
| Bot SDK | `sdk/python` (`backgammon_bot`) | `BotClient`, a `Bot` protocol and `BotRunner`, which handles reconnects and command ids for external bots; it speaks the Bot API over the network with the protocol's models (BG-51). |
| MCP server | `sdk/mcp` (`backgammon_mcp`) | A stdio MCP server whose tools let an LLM client start a match against a built-in bot, find its matches, read a match and act in it (BG-61, BG-62), through the Bot API with an ordinary bot token. |
| Database | PostgreSQL 17 or later (from M3) | Guests and their sessions, bots and their tokens, the append-only `match_events` log, match snapshots, bots' ratings. |
| Contracts | `contracts/` (fixtures from M1, OpenAPI from M2) | The generated OpenAPI document, and the golden fixtures shared by pytest and Vitest. |

After M0 only the skeletons of the engine and the frontend exist. The table describes the target, and `.knowledge/00-getting-started/02-repository-tour.md` shows when each part arrives.

Dependencies point toward the engine. The engine depends on nothing, the server never depends on training, and the SDKs reach the server only over the network. [ADR-002](ADR-002-layering-and-package-boundaries.md) gives the full rules and how tools enforce them.

## Turn flow

A turn shows most of the design at once. The example is a browser seat that rolls and then moves; a bot or an LLM goes through the same steps over its own transport.

```mermaid
sequenceDiagram
    participant C as Client of the acting seat
    participant S as MatchSession
    participant L as Event log
    participant O as Other seat and spectators

    S-->>C: decision_required (roll or double)
    C->>S: roll (cmd_id, turn_id)
    S->>S: draw the dice, decide
    S->>L: append DiceRolled, commit
    S-->>C: event DiceRolled (seq), then ack
    S-->>O: event DiceRolled (seq)
    S-->>C: decision_required (play, with the graph)
    Note over C: walk the graph locally (click, drag, undo, confirm)
    C->>S: submit_play (cmd_id, turn_id, play_id)
    S->>S: check the leaf, decide
    S->>L: append PlayMade, commit
    S-->>C: event PlayMade (seq), then ack
    S-->>O: event PlayMade (seq)
    S-->>O: decision_required to the other seat
```

1. At the start of a turn the acting seat receives `decision_required`, whose `kind` says what it may do, for example roll or double.
2. The client sends `roll` with a fresh `cmd_id` and the current `turn_id`. The command joins the match's queue, so the `MatchSession` handles it alone.
3. The session draws the dice from its dice source, runs `decide`, and appends `DiceRolled` with the expected version. The dice are committed before anyone sees them ([ADR-004](ADR-004-event-sourced-match-decider.md)).
4. After the commit, the session publishes the event, with its `seq`, to the players and spectators, then acknowledges the command; the decision that follows may come before or after the `ack`.
5. The acting seat receives a new `decision_required` that carries the legal-move graph ([ADR-003](ADR-003-legal-move-graph.md)). The player moves checkers by click, drag or keyboard. The client only follows the graph's edges, with undo and confirm, and does not contact the server meanwhile.
6. On confirm, the client sends `submit_play` with the id of the leaf it reached. The session checks that the id is a leaf of this turn's graph, appends `PlayMade` (and `GameWon` when the game ends), commits and publishes.
7. The other seat receives `decision_required` for its turn, and the cycle repeats.

A command sent again with the same `cmd_id` gets the same `ack` again, and one with an old `turn_id` gets `STALE_TURN` ([ADR-005](ADR-005-real-time-protocol.md)).

### Other flows

- **Reconnect.** A client sends `hello` with the last `seq` it applied. The server replays up to 200 missed events or sends a snapshot, then re-sends the pending decision.
- **Bots and LLMs.** An external bot or the MCP server polls `GET /api/v1/bot/decisions?wait=30`, which returns as soon as one of its seats must act, and answers with `POST /api/v1/bot/matches/{id}/commands`; or it holds one socket, `/ws/bot`, which pushes each decision of all its matches and takes its commands (BG-50). Either way it authenticates with the Bearer token the operator issued, and sends the browser's commands through the same match sessions. Built-in bots answer from a process pool through the match's queue, with a deadline and a heuristic fallback.
- **Training.** `backgammon_training` trains the network by self-play, offline: greedy self-play at 0 plies on the engine, TD(λ) with eligibility traces and a hand-written backward pass that a finite-difference test proves, in float64 checkpoints that resume exactly, with a learning curve against PubEval (`backgammon-train`, BG-54). A new model is promoted only if it beats the champion (PubEval, for the first) with 95% confidence over 10,000 duplicate-dice games: `backgammon-gate` plays it as it will ship, in float32, and writes a gating report; `backgammon-promote` copies it into the champion's folder only on a report that passed, names the hash of the weights it writes and is the newest for that candidate. The champion's weights are committed in `backgammon_ai/models/champion/` for the package to load: `weights.npz`, a versioned `manifest.json` that carries the gate's summary (format 2), and the gating report, which `backgammon_ai.td` reads strictly, checking its encoding, shapes and hash ([ADR-013](ADR-013-numpy-td-training.md)). Recorded matches can feed analysis and training too.
- **Contracts.** The Pydantic models are exported to `contracts/openapi.json`, from which the TypeScript client and its Zod validators are generated. CI fails if they drift ([ADR-006](ADR-006-contract-codegen.md)).

## The server's application layer

`backgammon_server` (from M2) follows the layers of [ADR-002](ADR-002-layering-and-package-boundaries.md). Its `application/` package holds the use cases and the ports they need, written as `typing.Protocol`s; `infrastructure/` holds the adapters that implement the ports; `main.py`, the composition root, wires them by hand. import-linter enforces the direction: the application imports no web or database framework, no protocol model and no adapter, and draws no random number, makes no id and reads no clock itself; only `main.py` imports the adapters.

```mermaid
flowchart LR
    subgraph application ["application: use cases and ports"]
        usecases["CreateGuest, ResolvePrincipal,<br/>VerifyBotToken, StartMatch,<br/>StartBotMatch, ListBotDecisions,<br/>HandleTurnCommand, GetMatchSnapshot,<br/>ListMyMatches, GetMatchReplay,<br/>the operator's RegisterBot, IssueBotToken,<br/>ListBots, RevokeBotToken, CleanUpGuests"]
        ports["Ports: a UnitOfWork over the match, user,<br/>session and bot token repositories,<br/>EventPublisher, DiceSource, Clock,<br/>IdSource, TokenSource, SessionHasher,<br/>RateLimiter, PositionAnalyser"]
        usecases --> ports
    end
    subgraph infrastructure ["infrastructure: adapters"]
        memory["InMemoryDatabase<br/>and its units of work"]
        postgres["PostgresDatabase and its units of work<br/>(when BG_DATABASE_URL is set)"]
        sources["SecureDiceSource, SystemClock,<br/>RandomIdSource, RandomTokenSource,<br/>InMemoryRateLimiter"]
        analyser["TDPositionAnalyser<br/>(the committed champion)"]
        bus["LocalEventBus"]
    end
    main["main.py: build_application"]
    engine["backgammon_engine"]
    usecases --> engine
    memory -.->|implements| ports
    postgres -.->|implements| ports
    sources -.->|implements| ports
    analyser -.->|implements| ports
    bus -.->|implements| ports
    main --> usecases
    main --> memory
    main --> postgres
    main --> sources
    main --> bus
```

### Use cases

| Use case | What it does | Who may call it |
|---|---|---|
| `CreateGuest` | Creates a guest user and its session, in one unit of work; the store keeps the hash of the session's id, and the cookie's grant carries the id | Anyone |
| `ResolvePrincipal` | Turns a session id into the principal of its user, comparing hashes in constant time; refuses unknown and expired sessions. `execute_and_renew` also extends a session that is due (at most once per renewal interval) and says which cookie to write again; the match socket's `execute` never extends | Anyone with a session id |
| `CleanUpGuests` | The operator's removal of the guests that hold no match and whose sessions expired before the retention, with their sessions; never a guest with a match, nor a bot (BG-52) | The operator's command line only |
| `StartMatch` | Creates a match against a bot or in hot-seat, and records `MatchCreated` | A person with the player role |
| `HandleTurnCommand` | Carries out every seat's action: start the next game, roll, play, double, take or drop, resign, accept or reject | A participant with the player role |
| `GetMatchSnapshot` | Returns the players, the state, the version and the turn id of a match | A participant |
| `ListMyMatches` | Lists the principal's own matches, newest first, page by page, each with its opponent, format, score, status and result from the principal's side | Anyone with a session: the principal's own, never another's |
| `GetMatchReplay` | Folds a match's log and returns a page of its events, each with the match after it and the network's analysis of its position (BG-64) | A participant: a seat in the match, no role |
| `VerifyBotToken` | Turns a presented bot token into the bot's principal and the token's id; refuses a malformed, unknown, revoked or orphaned token (BG-49) | Anyone with a token; the Bot API calls it before anything else (BG-50) |
| `StartBotMatch` | Starts a match between an outside bot and a built-in bot (one that decides through an agent), at most 10 unfinished per bot, and starts its session so the first game begins at once (BG-50) | A bot with the player role: the one case where a bot starts a match |
| `ListBotDecisions` | Lists the decisions a bot owes in each of its unfinished matches, building their sessions as a `hello` does; a match that cannot be loaded is logged and skipped (BG-50) | A bot with the player role |
| `ListBotMatches` | Lists the matches where a bot holds a seat, newest first, page by page (BG-44's read model and cursor), each with the opponent, format, score, status, the result from the bot's side and whether the match waits on the bot (BG-60) | A bot with the player role: its own matches, never another's |
| `GetBotMatch` | Reads one of a bot's matches: its line, the match as it stands and the decision the bot owes; a match that does not exist, another bot's and a guest's are refused alike with `MatchNotFoundError` (BG-60) | A bot with the player role, with a seat in the match |
| `RegisterBot`, `IssueBotToken`, `ListBots`, `RevokeBotToken`, `SetUpBotMatch` | The operator's: register an outside bot as a user of kind bot owned by nobody, issue it a token whose secret comes back once, list the bots with their tokens, revoke a token by its prefix (BG-49), and set up a match between two bots (BG-60) | The operator, from the command line only (ADR-010): no principal, and no route |

The use cases see engine values and the application's own values only: ids are `NewType`s, and commands and results are frozen dataclasses. Each checks its `Principal` (a guest or a bot, which hold the player role) before anything else, so a browser, a built-in bot and later an MCP client meet the same rules. Bots are users: a match against a bot seats the bot's user, and the bot acts with its own principal. A match is created between games; `StartNextGame` starts each game, the first included.

### One command, one unit of work

```mermaid
sequenceDiagram
    participant S as A seat, through the api or a MatchSession
    participant U as HandleTurnCommand
    participant W as Unit of work
    participant D as Dice source
    participant P as Event publisher
    S->>U: TurnCommand (cmd_id, turn_id, action)
    U->>W: load the snapshot and the newer events
    U->>U: check the seat, the cmd_id and the turn_id
    U->>D: draw the dice the action needs
    U->>U: decide with the engine, fold the events
    U->>W: append after the expected version, save the snapshot
    U->>W: commit
    U->>P: publish the events, numbered by seq
    U-->>S: TurnOutcome (events, state, version)
```

- **The match's storage.** A match is a row, holding its seats and the latest snapshot of its state with the version it was folded to, and a log of events numbered from 1 without gaps, each with the id of the command that caused it. The row is written in the same unit of work as the events; loading a match folds any newer events onto its snapshot.
- **Turn ids.** The turn id of a decision is the match's version when the decision is issued: the `seq` of its last event. A command that carries any other turn id is refused with `StaleTurnError` (`STALE_TURN`).
- **Command ids.** A command id the match has already recorded returns the events it recorded, marked as a duplicate: nothing is written, drawn or published. This check comes before the turn id's, so a retry whose turn has passed is still recognised.
- **Conflicts.** The store refuses an append after another version than the match's, or with a command id the match has recorded, either at the append or at the commit. `HandleTurnCommand` then runs the command once more: the rerun sees the new version, so it answers with the duplicate or with `STALE_TURN`.
- **Dice.** They are drawn from the dice source after the checks, recorded by the engine in `OpeningRolled` or `DiceRolled`, committed, and only then published. Tied opening rolls are drawn again within the same command. Dice drawn for a command the engine refuses are never stored or shown.
- **Errors.** The application's errors fall into four groups (authentication, permission, not found, conflict) plus `StaleTurnError`, `MatchSessionClosedError` and the abuse limits' `LimitReachedError` (BG-50); the engine's refusals pass through unchanged. The delivery layer maps both to statuses and error codes (BG-23, BG-24).

### Adapters and the contract suite

- **In memory, with real transactions.** In M2 every adapter lives in the process. The units of work of `InMemoryDatabase` stage their writes, read them back, hide them from others until the commit, and check them at the commit against what was committed meanwhile (free ids, the expected version, unique command ids), applying all of them or none.
- **PostgreSQL** (from M3, [ADR-009](ADR-009-persistence-and-contract-tests.md)). `PostgresDatabase`, in `infrastructure/postgres/`, holds an async SQLAlchemy engine over psycopg 3; its units of work implement the same ports, with the same semantics. Each owns one `AsyncSession`, stages its writes, reads them back first, and writes them all at the commit in one transaction; the keys refuse what other units of work committed meanwhile, so the first to commit wins, and the database's errors become the ports' errors.
  - **Tables.** `users` (guests and bots), `sessions` (keyed by the SHA-256 hash of the session id, with an index of `(user_id, expires_at)` for the clean-up), `matches` (the seats and each seat's difficulty, the version, the snapshot as JSON, GNU Backgammon's Position ID and Match ID, and whether the match is over, `finished`, derived from the snapshot, with a partial index of the unfinished matches), `match_history` (the history read model, below), `bot_tokens` (the operator's Bearer tokens, below), `match_events` (keyed by `(match_id, seq)`), `match_commentary` (what the bots said with an event, keyed by `(match_id, seq, author, kind)`, BG-66), `match_commands` (keyed by `(match_id, cmd_id)`, one row per command with the range of the log it wrote), and the paid models' `operator_settings` and `llm_usage` (below).
  - **Stored formats.** A storage codec writes each event as its type, a schema version and a JSON payload, and each snapshot as JSON with its own schema version; a snapshot that cannot be read is rebuilt from the log.
  - **Migrations.** Alembic's revisions ship in the package; `backgammon-db` runs Alembic's commands against `BG_DATABASE_URL`, and `make db-migrate` runs `backgammon-db upgrade head`.
- **Sources.** `SecureDiceSource` draws dice with the `secrets` module; `SeededDiceSource` repeats its dice for a seed, for tests and reproducible runs only. `SystemClock` tells the time in UTC, and `RandomIdSource` makes UUID ids and 256-bit session ids. `RandomTokenSource` makes the bot tokens and hashes the presented ones (below), and `Sha256SessionHasher` hashes the session ids, which the stores keep instead of the ids.
- **Delivery.** `LocalEventBus` hands each commit's events to its listeners, inside the process (ADR-005).
- **One contract suite.** A repository contract suite in `backend/server/tests/` states what every store must do, and runs unchanged against both: in memory, and against PostgreSQL 17 in a container that testcontainers starts once per test session, with a fresh database per test (ADR-009). Without Docker, a local run skips the PostgreSQL tests and says why; in CI it fails them.
- **Unfinished matches.** `MatchRepository.unfinished` lists the matches that are not over, all of them or one user's, oldest first; both stores implement it, and the contract suite checks it.
- **The history read model** (BG-44, ADR-004 and ADR-009). `MatchRepository.history` lists the matches where a user holds a seat, newest first by start time and id, after a keyset cursor, at most `limit` of them: one `HistoryEntry` per match with its seats, length, Jacoby flag, score, winner and times. In PostgreSQL the entries are the table `match_history`, one row for each user who holds a seat (a hot-seat match has one), with the index `ix_match_history_user_started` on `(user_id, started_at, match_id)`, so a user's page is one range scan that reads no snapshot. The rows are staged with the match and written in the same commit: inserted with a new match, their score, winner and last write updated with each changed one, so they never disagree with it. The in-memory store derives the same entries from its match rows, and the contract suite holds both to the same answers; revision `0003` backfills the rows of the matches already stored.
- **Bot tokens** (BG-49, [ADR-010](ADR-010-guest-only-identity.md)). An outside bot is a user of kind bot, owned by nobody; the operator, whoever runs the server, registers it and issues its tokens with `backgammon-bots` (`create`, `issue`, `list`, `revoke`; see `.knowledge/02-protocol/05-bot-tokens.md`), which works on the database of `BG_DATABASE_URL` and nothing else, since the in-memory store lives inside the server's process. A token is `bgb_` and 256 random bits (43 URL-safe characters) from `secrets`; the table `bot_tokens` keeps its SHA-256 hash (unique), a unique 12-character display prefix for the listings, the bot's id, an optional label, and the issue, last-use and revocation times, and never the token, which `issue` prints once on standard output. `VerifyBotToken` hashes what a bot presents (a text that is not shaped like a token is refused unhashed), looks the digest up through its key, compares it again in constant time, refuses a revoked token or one whose bot is gone, and records the use at most once a minute; revoking and using write separate columns, so a use from a stale read never undoes a revocation. `TokenSource` and the hashing are a port, so a keyed hash could replace the plain one; built-in bots hold no token. The repository contract suite checks the token queries on both stores; revision `0004` creates the table.
- **Guest sessions** (BG-52, [ADR-010](ADR-010-guest-only-identity.md)). The cookie carries a session id, 256 random bits; the table keeps its SHA-256 hash (`Session.token_hash`, no `repr`), so a leaked table opens no session, and `SessionHasher` is the port that hashes (`hashlib` stays out of the use cases). A session slides: `SessionPolicy(lifetime, renewal)` says a session is due `renewal` after its last extension, and `SessionRepository.extend` moves its expiry later in the unit of work (staged, written as an update that never shortens, so two extensions that race leave the later one; the in-memory store applies the same rule). `UserRepository.remove_idle_guests` stages the removal of the guests that hold no seat in any match (read from `match_history`) and none of whose sessions expires at or after the cutoff, with their sessions: the unit of work reads them as gone, the others see them until the commit. The same contract suite runs these on both stores. An expiry takes away a guest's way in, not its data: no matches, logs or history rows are ever removed by it. Revision `0005` renames `sessions.id` to `token_hash`, hashes each row in place with PostgreSQL's `sha256`, and indexes `(user_id, expires_at)`; its downgrade deletes the sessions, because a digest must never become a usable session id.
- **Replays.** `GetMatchReplay` folds the match's log with the engine (`fold_events`, as the live channel does) and returns a page of frames, each an event and the match after it; the last frame is the stored snapshot, which a gate test checks on both stores and a Hypothesis property checks on generated matches. A page holds at most 500 frames, because a log has no bound; every page folds the whole log, which a long money session makes slower, and checkpoints of the state could bound later.
- **Position analysis** (BG-64, [ADR-013](ADR-013-numpy-td-training.md)). The application's `PositionAnalyser` port values a batch of positions (a board and the side about to roll) and answers each one's chances for both sides, or `None` when it cannot; `analyse_frames` decides which frames of a replay page have a position, deduplicates them and asks the port once, and `analyse_state` asks it for one state, which the network bots' commentary (BG-66) uses, so the network has one path in. A game's end is never asked of the network: its exact result is read from the `GameWon` event, because a drop and a resignation end a game on a board still in play. The adapter, `TDPositionAnalyser` in `infrastructure/analysis.py`, runs the batch through `TDEvaluator.probabilities` in a worker thread (`asyncio.to_thread`), flips the side on roll's chances for the other side, logs and answers `None` if the network fails, and `champion_analyser()` loads the committed champion once, at start-up, answering no analyser, with a warning, if it cannot be loaded. `build_application(analyser=...)` wires it into `GetMatchReplay` and `Application.analyser`; the champion ships inside the `backgammon_ai` wheel, which the image installs, so the image carries it. The analysis of a 400-frame replay takes about 1 ms, so nothing is cached. The field is `ReplayFrame.analysis`; a replay with no champion is the replay without it, never an error.
- **The built-in bot catalogue** (BG-63). The application owns the `Catalogue` port (`bots()` and `find(bot_id)`, both async, since a later bot's availability may depend on the store or a setting), its values (`CatalogueBot`, `BotRating`, `SeatOptions`) and the use case `ListBotCatalogue`; `seat_of(catalogue, bot_id)` is the one way a use case turns an id into a bot to seat, refusing an unknown id (`BotNotFoundError`, 422 `NOT_FOUND`) and one that cannot play (`BotUnavailableError`, 409 `BOT_UNAVAILABLE`), and it knows nothing about who sits opposite, so a guest's match (`StartMatch`), an outside bot's (`StartBotMatch`) and a later match between two catalogue bots seat their bots the same way. `infrastructure/catalogue.py` implements it from `backgammon_ai`: a `CatalogueEntry` is data (id, name, summary, the ratings report's key, a seat factory `(pool, tuning, options) -> Agent` and an async availability check), `ladder_entries()` is the seven rungs, `BuiltInCatalogue` orders them (the fixed order, with the rated bots sorted by rating among the places they hold) and builds every agent; `infrastructure/ratings.py` reads the offline ratings report once, with BG-59's strict reader, and leaves the ratings out, logged, when it cannot; the ratings are shown next to the fixed order of the ladder, never sorted by. The server's pool starts its workers with `warm_champion`, so the TD seats (`ChampionPolicy`, a few dozen bytes pickled) find the network loaded. `StartMatch` also limits a guest to 5 matches against bots in progress (unfinished and written in the last hour). No database change: the bots are `users` rows and the ratings are a file. See the bot ladder page of `.knowledge/03-ai/`.
- **Claude in the product** (BG-65, [ADR-014](ADR-014-claude-opponent-and-cost-controls.md)). The composition root appends three catalogue entries, one per Claude model, when the `llm` extra and `BG_ANTHROPIC_API_KEY` let it: `main.py` is the only server module that imports `backgammon_ai.llm` (an import contract keeps it so), and the SDK only to build the client. An entry offers difficulties, is *metered* and is *hidden* while unavailable, so `BuiltInCatalogue` lists it only while the operator's guards let it play and still finds it, to refuse it with 409 `BOT_UNAVAILABLE`. `MatchSessions` asks a `BotSeating` port for each bot seat's agent, with the match's id and the seat's difficulty, which `Seats` and the `matches` row keep (revision `0006`); `CatalogueSeating` builds a new agent per seat from the entries' factories, and a mapping of agents is still a seating (`FixedSeating`). Each Claude seat is a `MeteredSeat` (`infrastructure/llm.py`, provider-neutral) around BG-34's agent, built for each decision with a gate the agent calls just before its call (BG-82's `before_call`): the seat refreshes the application's `LlmGuard` (an async read of the live `KillSwitch` and of the day's spend), and the gate lets the call start, holding its bound against the `DailyBudget` (US dollars per UTC day, shared by every provider), or makes the heuristic bot play with one `FallbackNotice`; a seat deadline drops a slow call. The `UsageRecorder` counts each call's cost in the day's spend at once and writes its record to `llm_usage` in a task of its own. Two ports outside the unit of work, `LlmUsageStore` and `OperatorSettingsStore`, each method its own transaction, have in-memory and PostgreSQL adapters and a contract suite. `StartMatch` and `StartBotMatch` store the difficulty and limit a player to one match against a metered bot in progress. Without a client, stand-in seats finish the stored Claude matches with the heuristic bot. The operator's `SetLlmSwitch`, `ReadLlmStatus` and `CleanUpLlmUsage` are wired into `backgammon-bots llm` only. See the Claude page of `.knowledge/03-ai/`.
- **Commentary** (BG-66). A seat may say one line with a decision: Claude's `comment` on its play, a network bot's `analysis` of the position its play leaves, or a metered seat's `notice` that it fell back to the heuristic bot (BG-65's `FallbackNotice`, which is still logged). Commentary is a *side record*, not an event: the engine's log stays rules only and a match replays the same without it (ADR-004). `Decision` gains an optional `Comment(kind, text)` (an additive change to ADR-012's contract: no policy sets it); the Claude agent fills it from its call, `MeteredSeat` and `StandbySeat` put the notice in the fallback decision they return, and `AnalysingSeat` (`infrastructure/commentary.py`, applied by `with_analysis` to the catalogue entries marked `analysed`, the three TD bots) asks BG-64's `analyse_state` for the position its agent's play leaves and says the bot's own chances in a fixed template (`TD 2-ply: wins 61%, gammon 18%`). The match session passes the decision's comment on the bot's `TurnCommand`, the only command that can carry one (the delivery layer builds every other from a message with no such field); `HandleTurnCommand` cleans it (`clean_commentary`: no controls, formats or line breaks, one space between words, at most 200 characters) into a `Remark` and gives it to `MatchRepository.append(..., remarks=)`, which stores it in the `match_commentary` table (revision `0008`: `(match_id, seq, author, kind)` key, the author's side, the line, checks on the kind, the side and the length, a foreign key to `match_events`) in the unit of work that appends the events, beside the **first** event the command recorded. A `RecordedEvent` carries its `commentary`, and both stores attach it when they read the log (`events`, `command_events`), so the use cases that read the log (`CatchUp`, `GetMatchReplay`) and the event bus that publishes after the commit hand every consumer the commentary with its event, once, with no change to the `EventPublisher` port; `recent_commentary` gives a snapshot catch-up its tail (the last 20 lines). A duplicate command is answered before anything is written, so it never stores or publishes a line twice. On the wire, `EventMessage`, `ReplayFrame` and `SnapshotMessage` gain a `commentary` of `CommentaryView` lines (`protocol_version` stays 2: a new key on server messages that the generated client ignores), so the players' socket, the watchers' socket (BG-67) and the replay carry it, under the access rule of the match (`require_viewer`). The text is untrusted model output: it is cleaned before it is stored, refused by the store's values and the wire models if it is not plain, and rendered as text by every client. See `.knowledge/artifacts/tickets/BG-66/spec.md`.
- **The live arena** (BG-67, [ADR-017](ADR-017-live-arena-and-watch-only-connections.md)). A guest starts an *exhibition*: a match between any two bots of the catalogue, Claude included, which plays itself, paced, and which anyone with a session watches live and replays afterwards. `StartExhibition` checks each seat through `seat_of` (so BG-65's kill switch and daily budget refuse a paid bot with 409 `BOT_UNAVAILABLE`), then the limits under one lock (the arena open and not full, one exhibition per guest, so many with a paid seat: `ExhibitionLimits`, `BG_ARENA_MATCHES`, `BG_ARENA_PAID_MATCHES`), and records the match through the shared `record_new_match` with `exhibition_by` set to the guest, the one column of revision `0007` (the flag, and what the per-guest limit counts; no foreign key). `SeatOptions.exhibition`, read from the row, lets `ArenaSeating` route an exhibition's seats to the arena's own seating (`infrastructure/arena.py`): a second `PolicyPool` (`BG_ARENA_WORKERS`), so a show never queues a guest's decision, and `PacedAgent` around every agent, which runs the decision and a sleep of `BG_ARENA_PACE` seconds together, so the pace never counts against a deadline. An exhibition is public: `require_viewer` and `require_reader` admit anyone to its catch-up, snapshot and replay, and `GetWatching` returns a watcher's place only when the row is flagged and both seats are bots. `MatchRepository.exhibitions(limit)` lists them newest first (a partial index serves it). A restart resumes an unfinished exhibition through the sweeper; finished ones are kept. No scheduler: a person starts each match.
- **Watch-only connections** (BG-67). A principal that holds no seat is admitted to `/ws/matches/{id}` as a *watcher* when `GetWatching` says the match is an exhibition, and refused with 4403 otherwise; the Origin allowlist and the session apply as for a player. `Connection` serves it with `participation.sides` empty: `hello` is answered with `welcome` (the protocol's `WelcomeMessage`: role `watcher`, perspective White, both players), then the same catch-up and presence; it owes no decision and builds no session; every command is refused with `FORBIDDEN` and never applied. Its messages are the new `WatcherMessage` union, beside `ServerMessage`, so players' clients and `protocol_version` (2) are unchanged. `MatchChannels` bounds watchers per match (100) and per client address (10), closing past them with 4429, and leaves watchers out of the presence of the seats.
- **Matches the operator sets up** (BG-60, [ADR-010](ADR-010-guest-only-identity.md)). Two bots meet only because the operator said so: `backgammon-bots match WHITE BLACK [--length N | --money | --jacoby]` calls `SetUpBotMatch`, an operator use case like `RegisterBot` that takes no principal, is a field of `Operator` and not of `Application`, and so is reachable from no route (a test lists the routes and the fields). The pair is an outside bot and a built-in one, or two outside bots; it refuses an unknown id, the same bot twice, two built-in bots and a retired bot (every token revoked), and records the match between games through the `record_new_match` that `StartMatch` and `StartBotMatch` share, with no publication: the command is another process, and the server builds the match's session when a bot asks, as after a restart. The startup sweeper resumes only matches where a built-in bot must act, so a match between two outside bots waits for both to connect. No database change: `history` and `unfinished` answer the reads.
- **Wiring.** `build_application()` in `main.py` builds all of it over one store (its `verify_bot_token` is the use case the Bot API will call): the PostgreSQL database that `BG_DATABASE_URL` names, or, in development without it, the in-memory database, which loses everything when the server stops, as a warning says at startup; production refuses to start without it (`database_for` raises a `SettingsError` that names `BG_DATABASE_URL`, BG-37); the URL is never logged. `start_application()` then seeds the built-in bots (the seven of the catalogue, BG-63, and the three Claude bots, BG-65, whether or not the server can call Claude), each added only if the store does not hold it, so a restart finds the same users, and sweeps the match sessions (below). `shutdown_application()` waits for the usage records being written once the sessions are closed, and disposes of the database last, once the pool is closed too. The operator's use cases (the bots', `SetUpBotMatch`, `CleanUpGuests` and the paid models' three) are wired apart, by `build_operator()`, into the `Operator` the command lines `bots_cli.py` and `guests_cli.py` call: they are not in `Application`, so no route of the delivery layer can receive them, and a test checks that no route or request of a guest reaches them.

### Match sessions and seats

Every command of an active match goes through its `MatchSession`, the match's single writer ([ADR-005](ADR-005-real-time-protocol.md)). The registry, `MatchSessions`, keeps one session per active match and builds it on first use, a command or a `hello`: it loads the match's snapshot and the events after it, and the match's seats, then starts the session. A server that restarts, or a session that retired when idle, picks the match up where the store left it.

```mermaid
sequenceDiagram
    participant C as Client seat
    participant R as MatchSessions
    participant S as MatchSession
    participant U as HandleTurnCommand
    participant N as DecisionNotifier
    participant A as Agent seat
    C->>R: submit(principal, command)
    R->>S: the match's session, built if needed
    S->>S: queue the command, take one at a time
    S->>U: execute(principal, command)
    U-->>S: TurnOutcome: events committed, then published
    S-->>C: the outcome
    S->>N: the decision of the client seat that must act
    S->>A: decide(request), in a task of its own
    A-->>S: the decision, queued as the bot's command
```

- **One writer per match.** A session takes its commands one at a time from an `asyncio.Queue`, whatever their source: a browser, a bot's decision, or the session itself. It runs each through `HandleTurnCommand` as one unit of work and hands each sender its own answer, the outcome or the error. Two commands of a match never decide on the same state, and the store never sees two of its units of work at once. Sessions share nothing mutable: each owns its queue, its view of the match and its tasks, and matches go on independently.
- **Seats.** A client seat decides from outside the server: a person, the same person on both sides in hot-seat, and from M3 an external bot. An agent seat is a bot's: the seating builds an `Agent` for each built-in bot's seat, with the match and the seat's difficulty ([ADR-012](ADR-012-policy-agent-split-and-process-pool.md), BG-65), and the session sends the agent's decisions as the bot's principal, so they meet the same checks as anyone's.
- **Who acts.** After each command that moved the match, `acting_seats` names the seats that must act: in a game, the side the phase waits for; between games, the agent seat when there is one, since the session starts every game of a match against a bot itself, and otherwise every person, asked to be ready; nobody once the match is over.
- **Decisions to the acting seat only.** A client seat that must act gets a `PendingDecision` (its holder, the side, the turn id and the state) through the `DecisionNotifier` port, once the command's sender has its answer. The delivery layer turns it into `decision_required`, with the graph of a play (BG-24); after a `hello`, it asks `MatchSessions.pending_decisions` for the decisions the seat still owes. An agent seat's agent decides in a task of its own, so the session never waits on a bot, and its decision comes back through the queue as a command with a new command id and the turn id it answers: a decision overtaken meanwhile is refused as stale and changes nothing.
- **Failures.** A refusal goes back to its sender. An agent or a delivery listener that fails is logged, and the session carries on. A stale turn that shows another writer moved the match makes the session read it again and catch up, so it never leaves its clients behind.
- **Lifecycle.** A session retires after ten minutes without commands, unless its agent is still deciding. `shutdown_application(app)` in `main.py` closes the sessions, which answers every waiting sender with `MatchSessionClosedError` and cancels the agents still deciding, then closes the process pool, then the database.
- **The startup sweep.** No client's `hello` ever waits on a bot, so a bot whose decision a restart interrupted would wait forever. At startup, before the server takes requests, `MatchSessions.sweep()` lists the unfinished matches of each agent's bot and builds the session of each one that waits on an agent: to roll, play or answer, or to start the next game. The session asks the agent again, and its decision comes back through the queue as the bot's command. A match that waits on its person stays lazy until the person's `hello`, a match with client seats only (hot-seat, and later outside bots) is never swept, and a match that cannot be loaded is logged and skipped.

## The server's delivery layer

`backgammon_server.api` (from BG-23) serves the REST API v1, a FastAPI app that stays a thin layer over the use cases ([ADR-002](ADR-002-layering-and-package-boundaries.md)), from BG-24 the live channel of each match, a WebSocket, and from BG-50 the Bot API, with which outside bots play. Each route resolves who is asking from the session cookie, or a bot's from its Bearer token, turns the protocol's request body or frame into an application value, calls one use case, and turns the result into a protocol model; the use cases check every seat and role. The REST reference is `.knowledge/02-protocol/04-rest-api.md`, the match socket's is `.knowledge/02-protocol/02-handshake-and-reconnect.md`, and the Bot API's is `.knowledge/02-protocol/06-bot-api.md`.

```mermaid
flowchart LR
    browser["Browser"]
    bot["Outside bot"]
    subgraph api ["api: REST API v1, match channels and the Bot API"]
        routes["Routers: health, guest sessions<br/>and me, matches, history"]
        channels["MatchChannels: handshake,<br/>fan-out, presence"]
        connections["Connections: reader, sender,<br/>bounded queue, feed"]
        sessions["Session cookie, principal,<br/>Origin check, limits,<br/>cookie renewal"]
        botroutes["Bot routes: me, decisions,<br/>matches, commands"]
        botchannels["BotChannels: the bots' feed,<br/>long-polls and sockets"]
        bearer["Bearer token, the bot<br/>and its rate"]
        views["Views: application values<br/>to protocol models"]
        errors["Refusals: errors to<br/>statuses and codes"]
    end
    usecases["application: CreateGuest, ResolvePrincipal,<br/>StartMatch, GetMatchSnapshot, ListMyMatches,<br/>GetMatchReplay, GetParticipation, CatchUp,<br/>VerifyBotToken, ListBotDecisions, StartBotMatch"]
    matchsessions["application: MatchSessions"]
    buses["infrastructure: event bus<br/>and decision bus"]
    limiter["infrastructure: InMemoryRateLimiter"]
    protocol["backgammon_protocol"]
    main["main.py: create_app"]
    settings["infrastructure: Settings<br/>(BG_ variables)"]

    browser -->|"JSON, bg_session cookie"| routes
    browser -->|"/ws/matches/{id}: cookie, Origin, frames"| channels
    bot -->|"JSON, Authorization: Bearer"| botroutes
    bot -->|"/ws/bot: Bearer, frames"| botchannels
    routes --> sessions
    routes --> usecases
    routes --> views
    routes --> errors
    channels --> sessions
    channels --> usecases
    channels --> connections
    connections --> matchsessions
    botroutes --> bearer
    botroutes --> botchannels
    botchannels --> bearer
    botchannels --> matchsessions
    bearer --> usecases
    bearer -.->|"RateLimiter port"| limiter
    buses -.->|"events, decisions"| channels
    buses -.->|"decisions"| botchannels
    views --> protocol
    errors --> protocol
    main --> api
    main --> settings
    main --> buses
```

- **Endpoints.** `GET /api/v1/health`, which answers 503 when the database does not answer within three seconds, for the Compose health check; `POST /api/v1/guest-sessions`, which creates a guest and its session (or returns the user of a valid one); `GET /api/v1/me`; `GET /api/v1/bots`, the built-in bots weakest first with their ratings (BG-63, no cookie); `POST /api/v1/matches`, against a bot of the catalogue (by its id) or in hot-seat; `GET /api/v1/matches/{match_id}`, the match's snapshot; `GET /api/v1/me/matches`, the principal's own matches, newest first, page by page with an opaque keyset cursor; `GET /api/v1/matches/{match_id}/replay`, the match's events with the match after each, in pages of at most 500 frames; `POST /api/v1/arena/matches`, which starts an exhibition between two bots, and `GET /api/v1/arena/matches`, the live and recent exhibitions, newest first (BG-67); and the Bot API's `GET /api/v1/bot/me`, `GET /api/v1/bot/decisions`, `POST /api/v1/bot/matches`, `GET /api/v1/bot/matches` (the bot's own matches, newest first, with an opaque keyset cursor), `GET /api/v1/bot/matches/{match_id}`, `GET /api/v1/bot/matches/{match_id}/detail` (BG-60) and `POST /api/v1/bot/matches/{match_id}/commands`, with `/ws/bot` (BG-50). A guest lists only its own matches, and only a holder of a seat replays one: no role reads another guest's (ADR-010); an exhibition between two bots is the one public match (ADR-017).
- **Sessions.** A browser carries one opaque cookie, `bg_session`, whose value is its session's id: HttpOnly, SameSite=Lax, `Path=/` so that the WebSocket channel gets it too, Secure unless local development turns it off, and as long-lived as its session (`BG_SESSION_LIFETIME_DAYS`, 30). Protected routes resolve it with `ResolvePrincipal.execute_and_renew` through a dependency that also counts the call against the guest's rate; no cookie, an unknown session or an expired one is 401. A session in use slides: when it is `BG_SESSION_RENEWAL_HOURS` (24) past its last extension the use case extends it, the dependency leaves the cookie to write on the request's state, and `SessionRenewal`, a plain ASGI middleware that wraps `send` only (FastAPI would drop a header set in a route that returns its own response, and `BaseHTTPMiddleware` wraps `receive`, which the Bot API's long-poll reads), appends `Set-Cookie` with a fresh `Max-Age`. The WebSocket channel (BG-24) reuses the cookie through `ResolvePrincipal.execute`, which never extends a session, since a handshake cannot set the cookie.
- **Origin check and limits** (BG-52). A router-level dependency, before the session is read, refuses with 403 `FORBIDDEN` a `POST`, `PUT`, `PATCH` or `DELETE` of the cookie routes whose `Origin` is not on `BG_ALLOWED_ORIGINS`, through `admits_origin`, the match socket's function: no `Origin` goes on (not a browser), `null` is refused. The Bot API and the health check carry no such check. Three limiters of the `RateLimiter` port, built by `build_application()`, answer 429 `LIMIT_REACHED` with `Retry-After`: guest creations per client address (`BG_GUEST_SESSIONS_PER_HOUR`, 120; the address is the connection's, never `X-Forwarded-For`, which uvicorn replaces for the proxies `FORWARDED_ALLOW_IPS` trusts; an IPv6 `/64` is one client), cookie calls per guest (600 a minute) and match starts per guest (60 an hour). `api/limits.py` holds the one function that counts a call and raises `RateLimitedError`, which the Bot API's token limit uses too.
- **Refusals.** One table maps the application's error groups and the engine's refusals to a status and a stable code (`NOT_AUTHENTICATED` 401, `FORBIDDEN` 403, `NOT_FOUND` 404, `STALE_TURN` 409, and so on); invalid requests are 422 `INVALID_MESSAGE`; anything unexpected is 500 `INTERNAL_ERROR` with a message that reveals nothing, and is logged. Every refusal is an `ErrorResponse`.
- **Bodies and the contract.** Responses are the protocol's models, written by `model_dump_json()`; FastAPI validates requests with the same strict models. The OpenAPI document at `/api/v1/openapi.json` holds exactly the protocol's schemas, one per model, which BG-25 exports to `contracts/openapi.json` ([ADR-006](ADR-006-contract-codegen.md)).
- **The match channel.** `/ws/matches/{match_id}` (BG-24) refuses a page whose `Origin` is not on `BG_ALLOWED_ORIGINS` at the handshake (the same list that guards the unsafe REST requests), then closes a socket with a code when the cookie is not valid (4401), the match does not exist (4404) or the user holds no seat (4403, from `GetParticipation`). The client's `hello` catches it up through `CatchUp`: up to 200 missed events, each with the match after it, or a snapshot. Every command goes through `MatchSessions`, one at a time per connection, and gets one `ack` or `error` with its `cmd_id`.
- **The Bot API** (BG-50). Outside bots hold client seats, like browsers, and act through the same commands and the same `MatchSessions`. Every bot route and the bot socket read the Bearer token of `Authorization` and nothing else (never a query string or a cookie, while the cookie routes never read the header); `VerifyBotToken` turns it into the bot's principal and the token's id, and each call counts against the token's rate (1,200 a minute) through the `RateLimiter` port, whose `InMemoryRateLimiter` keeps a sliding window per key on the injected clock. `GET /api/v1/bot/decisions?wait=N` lists the decisions the bot owes (`ListBotDecisions`) and, when there are none, waits on a bell that the decision bus rings for the bot, up to 30 seconds, one waiting poll per token; a client that leaves ends its poll at once. `POST /api/v1/bot/matches/{id}/commands` reads a `CommandMessage` in JSON mode and submits it; `POST /api/v1/bot/matches` starts a match against a built-in bot (`StartBotMatch`, 10 in progress per bot). A bot finds its matches without a lobby (BG-60): `GET /api/v1/bot/matches` is BG-44's history read model and keyset cursor over the bot's own seats (`ListBotMatches`, with the page loop `ListMyMatches` shares), each line with whether the match waits on the bot, which the match's session says, as the poll's decisions do; `GET /api/v1/bot/matches/{id}/detail` (`GetBotMatch`) adds the match view and the decision owed, and answers 404 alike for a match that does not exist, another bot's and a guest's. `GET /api/v1/bot/matches/{id}` keeps BG-50's `MatchSnapshot`, which the SDK reads. `/ws/bot` is a `BotConnection`, which shares the match socket's reader, sender and bounded queue (`SocketConnection`): after `hello` it sends every pending decision of every match, then each new one, read afresh from the match's session and never twice; it verifies the token again before each command and every 30 seconds, and closes with 4401 once the token is revoked.
- **Fan-out without waiting.** `MatchChannels` listens to the event bus and the decision bus: each batch of committed events goes to every connection of the match that has said `hello`, each pending decision to its holder's connections only, and the presence of the seats to all when it changes. Each connection has its own bounded queue and sender task, so a listener never waits and a slow client never holds up its match session; a connection 64 items behind is closed with 1013 and catches up when it reconnects. The sender reads the catch-up and forwards the live events through the same queue, so each connection sends each event once, in order, and only the decisions still current.
- **The single-page app.** When `BG_STATIC_DIR` names the built frontend, `create_app()` mounts `api/spa.py` last, so every route of the API wins over it (BG-29). It serves a file of the build as it is, with the hashed files under `assets/` cached for ever and everything else revalidated; it answers a path without a file extension that is not a file, such as `/matches/<id>`, with `index.html`, so a reload or a shared link reaches the router of the page; it answers a missing file with an extension, and every unknown path under `/api` or `/ws`, with a 404 (the latter in the API's JSON error), never with the page. It refuses to start without an `index.html`.
- **Settings and wiring.** `infrastructure/settings.py` reads `BG_ENV`, `BG_COOKIE_SECURE`, `BG_ALLOWED_ORIGINS`, `BG_DATABASE_URL`, `BG_STATIC_DIR`, `BG_SESSION_LIFETIME_DAYS`, `BG_SESSION_RENEWAL_HOURS`, `BG_GUEST_RETENTION_DAYS` and `BG_GUEST_SESSIONS_PER_HOUR`, and refuses insecure cookies in production and a renewal that is not shorter than the lifetime; the rule that production needs a database lives in `main.py`'s `database_for`, not here, so the tools that only read the settings (`backgammon-db`) do not depend on it. `create_app()` in `main.py` reads them, builds the server with `build_application(settings=)` (the session policy and the guest limit come from them), subscribes the match channels to its buses and the Bot API's channels to its decision bus, and builds the API over its use cases; uvicorn serves that factory on port 8000, with the `websockets` library for the sockets, which negotiates `permessage-deflate`. The app's lifespan starts the server with `start_application()` before it takes requests; a database that does not answer, or is not migrated, fails the start. At the end, the lifespan closes every socket (1012) and ends the waiting polls, then calls `shutdown_application()`: the match sessions, the policy pool's workers, then the database.
- **Boundaries.** import-linter keeps `api` and `infrastructure` apart: `api` imports the application and the protocol but no adapter, and mints no id; `infrastructure` imports no web framework and no protocol model; only `main.py` imports either, and the operator's command line reaches the adapters through it. No module of the server imports a WebSocket library: it speaks ASGI through Starlette.

### Logs and correlation (BG-73, ADR-018)

The server writes structured logs, one JSON object (or, in development, one readable line) for each event, with stable event and field names (`BG_LOG_FORMAT`, `BG_LOG_LEVEL`). The outermost layer of the app, `api/request_log.py` (outside Starlette's error middleware), gives each request a request id (the client's `X-Request-ID` when it is well formed, echoed in the response) and each socket a connection id, and writes the one request line of every request: method, route template, status, duration and, for a refusal, the error code; uvicorn's own access log is off. Where a match's socket is served and where a command is carried out, the match id and the command id join them in a context variable (`application/logs.py`); a match session carries the sender's ids across its queue and binds them again around the use case, so one command's lines share their ids from the socket's frame to the event's append. The handler (`infrastructure/logs.py`) masks the secrets the process holds, and no line ever carries a cookie, a token, a key, a body or a query string. The operator's page, `.knowledge/05-operations/04-reading-the-logs.md`, lists the events and fields. Tracing and hosted services are out of scope.

### Metrics (BG-74, ADR-018)

The server counts and times what it does and serves it at `GET /metrics`, outside `/api/v1`, in the Prometheus text format (`BG_METRICS_ENABLED`, `BG_METRICS_TOKEN`). It is off in production unless asked, and a token that is set is always required; production with the metrics on and no token does not start. The use cases, the match sessions, the sockets and the request layer record through a port of the application (`application/metrics.py`, whose default is a null object), and `infrastructure/metrics.py` is the one adapter over `prometheus-client`, with a registry of its own and one collector for the levels that are read at each scrape (the database, the live sessions, the process pools, the day's spend), which the composition root's sampler gathers. A bot's decision is timed at its agent, an exhibition's pace excluded (`infrastructure/timed.py`). Labels are the fields ADR-018 allows, and the adapter bounds the values a client or a provider could choose, so the series do not grow with matches, guests or requests; a test creates a hundred matches to show it. An optional Compose profile, `observability` (`make observability-up`), runs Prometheus with five alert rules and Grafana with one dashboard from files in `observability/`; a test checks that every metric they name is in the registry. The operator's page is `.knowledge/05-operations/05-reading-the-metrics.md`.

## The bot SDK

`sdk/python` (`backgammon_bot`, BG-51) is how a Python program plays on the platform. It is a client of the Bot API and nothing else: it depends on `backgammon_protocol` (the same Pydantic models, so the wire has one definition), `httpx2` and `websockets`, and import-linter forbids it to import the server, the engine or the AI package, and the platform's packages to import it. Its modules form layers that import-linter keeps too:

```mermaid
flowchart TB
    runner["runner: BotRunner, MatchResult, SeenTurns"]
    client["client: BotClient (REST, the only user of httpx2)"]
    transports["long_poll: LongPollTransport<br/>socket_transport: SocketTransport (the only user of websockets)"]
    ports["ports: Transport, BotApi, PollApi<br/>bot: the Bot protocol"]
    leaves["backoff, ids (UUIDv7), bearer"]
    errors["errors: one hierarchy"]
    runner --> client --> transports --> ports --> leaves --> errors
```

- **A bot only decides.** `Bot` has one asynchronous method for each kind of decision: `choose_play` (the only one a bot must write), `offer_double`, `respond_to_double`, `respond_to_resignation` and `next_game`, each given the whole `BotDecision` with its legal plays. A class subclasses `Bot` to inherit the defaults, which never double, take every double and accept every resignation. The server decides what is legal, so a bot can only choose among the legal plays it was offered.
- **Two transports, one port.** `Transport` has `connect`, `receive`, `send` and `close`, and says whether the server pushes decisions. `SocketTransport` holds `/ws/bot`: one task reads the socket and sorts what it reads, a decision into the queue `receive` reads, an `ack` or an `error` to the `send` that waits for its `cmd_id`, in whichever order the ack and the next decision come; a close code becomes the error every wait gets (4401 `TokenRejectedError`, 4426 `UnsupportedVersionError`, 4429 `TooManyCallsError`, the others `ConnectionLostError`). `LongPollTransport` is a poll to receive and a POST to send. Neither raises anything of its library.
- **The runner keeps the rules.** `BotRunner` answers each decision once (it remembers the highest turn id seen for each match, which also drops what a `hello` or a poll lists again), gives each command a UUIDv7 `cmd_id` before it is first sent and sends it again with the same id when its answer is lost (as soon as the pump has reconnected, or after the backoff), waits `Retry-After` or `retry_after` when a limit is reached, drops an answer refused as `STALE_TURN`, and ends the run on any other refusal or an error of the bot's own, because those are bugs. After a poll, it waits for its answers before it polls again: a poll lists every pending decision, so asking earlier would spend the minute's calls on repeats. It reconnects with a backoff, starts matches against a built-in bot (`play_matches`), reads a match it started when it has been quiet (no decision comes for a finished match) and reports its `MatchResult`; `stop()` gives the answers in flight a grace period and closes everything.
- **Secrets.** The token is sent in the `Authorization` header and kept in a private slot: it is in no URL, message, log line or `repr`.
- **Tests.** The ports have in-memory fakes; the client runs against an `httpx2` mock transport, the socket against a real scripted WebSocket server; a Hypothesis test injects faults (a command lost before the server, an applied command whose answer is lost, a dropped link) and checks that each command is applied once; and the example bot plays whole matches against the Random bot on the real server, served by uvicorn inside the test, over each transport, with a proxy that cuts the connection after the server has applied a command.

The MCP server (`sdk/mcp`, below) builds on `BotClient`; the SDK's page in the AI chapter (`.knowledge/03-ai/10-python-bot-sdk.md`) is its reference.

## The MCP server

`sdk/mcp` (`backgammon_mcp`, BG-61) lets an LLM client such as Claude Code or Claude Desktop play a match. It is a stdio MCP server built on the MCP Python SDK (version 2, pinned: `MCPServer` is what FastMCP became), and a client of the Bot API like the bot SDK: it uses the SDK's `BotClient` with an ordinary operator-issued bot token and has no other way in, so a model gets no access that a bot does not have. It depends on `backgammon_bot`, `backgammon_protocol`, Pydantic and the MCP SDK; import-linter forbids it to import the server, the engine or the AI package, forbids anything to import it, and lets only `server.py` import the MCP SDK. Its modules form layers that import-linter keeps too:

```mermaid
flowchart TB
    cli["cli: the backgammon-mcp command, the token check"]
    server["server: MCPServer, the tools and the rules resource (the only user of the MCP SDK)"]
    player["player: what each tool does, over the BotGateway port"]
    views["describe, render: the views a model reads, and their text"]
    leaves["views, notation: the views, and plays in notation"]
    ports["ports, rules, settings"]
    errors["errors: one hierarchy"]
    cli --> server --> player --> views --> leaves --> ports --> errors
```

- **Tools a model can use blind.** Four tools read (`get_match_state`, `list_legal_plays`, `wait_for_turn`, `list_matches`) and seven act, one Bot API command each (`roll_dice`, `make_play`, `offer_double`, `respond_to_double`, `offer_resignation`, `respond_to_resignation`, `ready_for_next_game`). The resource `backgammon://rules` is the rules text written for a model. Every result is a text and the same facts as structured content, from the bot's seat: `you` and `opponent`, every point on the bot's own numbering, the numbering of the legal plays.
- **The server stays the authority.** The package never works out a legal play: a model chooses among the numbered plays the Bot API lists (by id or by notation), and any other choice is refused by the Player or the server and applied by no one (ADR-003). Each action carries the `turn_id` of the decision the model was shown, so one that answers a decision that has passed is refused as stale.
- **The Player keeps the rules the Bot API asks of a client.** A command gets a UUIDv7 `cmd_id` and, when no answer comes, is sent again as the same object a few times, so it is applied once; a 429 becomes a tool error naming the wait, never a retry loop; `wait_for_turn` takes a lock (a token has one waiting poll) and polls `/decisions` in short slices, reading the match's detail between them, because there is no per-match wait and a match that ends on the opponent's move wakes no poll. A refusal always says why and what the model owes.
- **Secrets and stdout.** The token is read once, held by the client in a private slot and sent in the `Authorization` header only; no module of the package reads it again, and a test searches every result, log and stream of a scenario that provokes each failure for it. Standard output carries only MCP frames; a start that cannot work (the token missing, refused or revoked, the platform not answering) is one line on standard error and status 1.
- **Tests.** A fake of the `BotGateway` port that models the platform's turn rule and injects faults; an in-memory MCP client session over the SDK's real client and an in-memory fake of the Bot API's routes; and, on the real app served in-process, whole matches against the Random bot through the tools (in memory, and over stdio in a real subprocess), with mistakes, a stale turn and a lost answer. The package has 100% line and branch coverage.

The page `.knowledge/03-ai/13-mcp-server.md` is the tool reference and the owner's guide to registering the server, which the owner approves and does, never an agent.

## Runtime and deployment view

### Development

- `make dev` starts the Vite dev server on `http://localhost:3000`; it forwards `/api` and `/ws` to the API (`BG_DEV_API_URL` changes where).
- `make api` runs the API alone on `http://localhost:8000`, with reload and the development settings (BG-23); its browsable documentation is at `/api/v1/docs`.
- `make db-up` starts the Compose stack's `db` service alone, published on `127.0.0.1:55432` by the development override, and prints the `BG_DATABASE_URL` to export; `make db-migrate` applies the migrations to it, and `make db-down` stops it, its data staying in the volume `make docker-up` uses too (BG-37). With the variable exported, `make api` keeps its data there, so a match survives a restart; without it, `make api` (development) keeps everything in memory.
- `backgammon-bots` registers outside bots and issues and revokes their tokens against that database (`uv run backgammon-bots create NAME`, `issue BOT`, `list`, `revoke PREFIX`; BG-49), sets up a match between two bots (`match WHITE BLACK`; BG-60), and turns the paid models off or on and shows their spend (`llm off`, `on`, `status`, `clean-up`; BG-65); it refuses without `BG_DATABASE_URL`.
- The Claude bots need the key in the environment of `make api`: `set -a; . ./.env; set +a; make api` exports the git-ignored `.env`, where `BG_ANTHROPIC_API_KEY` lives (BG-65).
- `make docker-up` runs the whole stack in Docker Compose, with the development override: uvicorn with reload, and Vite on port 3000, which proxies `/api` and `/ws` to the app (BG-29).

### Docker Compose (BG-29)

```mermaid
flowchart LR
    browser["Browser"]
    subgraph compose ["Docker Compose: backgammon-ai"]
        web["web: Vite on :3000<br/>(development override only)"]
        app["app: one uvicorn worker on :8000<br/>API, sockets, built SPA"]
        migrate["migrate: backgammon-db upgrade head<br/>(one-shot, same image)"]
        db[("db: postgres:17.11<br/>volume db-data")]
    end
    browser -- "http://localhost:3000" --> web
    browser -- "http://localhost:8000" --> app
    web -- "/api, /ws" --> app
    migrate --> db
    app --> db
```

- One multi-stage `Dockerfile` builds the frontend with Node, installs only the server's dependency closure from `uv.lock`, with its `llm` extra (the providers' SDKs, which the Claude bots use when the key is set, BG-65), into a virtual environment (no dev tools, no training package), and copies both into a slim Python image that runs as the fixed non-root user 10001. A single uvicorn worker serves the API, the match sockets and the built single-page app (`BG_STATIC_DIR=/app/static`); the image's `HEALTHCHECK` asks `GET /api/v1/health`, which answers 503 when the database is down (BG-36). The base images are official ones at exact tags, published at least 14 days before the ticket.
- `compose.yaml` runs PostgreSQL with a named volume and a `pg_isready` health check, the one-shot `migrate` job from the app's own image, and the app, which starts once the database is healthy and the migration has completed. It mounts nothing from the host, and the app's container has a read-only root file system and no capabilities. It runs over plain HTTP, so it defaults to `BG_ENV=development` and `BG_COOKIE_SECURE=false`; the image's own default stays production with secure cookies, and production refuses an insecure cookie. `compose.override.yaml` adds the development layer: reload, Vite on port 3000 with the sources mounted read-only, and the database's port on `127.0.0.1` only. The app's `BG_DATABASE_URL` comes from the file, so a match survives `docker compose restart app` (BG-37); `BG_ANTHROPIC_API_KEY` and the paid models' settings are passed from the environment or the `.env`, empty by default (BG-65). `compose.e2e.yaml` runs the stack for the Playwright tests (BG-30).
- **The operator's commands** run in the app's container, against the Compose database: `docker compose exec app backgammon-bots list` (BG-49).
- **One instance, one worker.** The `MatchSession` actors and the event fan-out live in that process. There is no Redis; PostgreSQL `LISTEN`/`NOTIFY` is the upgrade path if more instances are ever needed.
- The training package is never installed in the image.

### Hosting

The platform is not deployed: it runs on the owner's machine, and ADR-016 records that as the decision (accepted 2026-12-28). The plan allowed a public deployment only on a host that is fully free, so every candidate was checked on 2026-12-26 against a written list ([ADR-016](ADR-016-deployment.md)): Hugging Face Spaces needs a paid plan for a Docker app, Render's free web service has a tenth of a core and its free database is deleted after 44 days, and Koyeb, Fly.io, Google Cloud Run, Oracle, Northflank and AWS ask for a card or give a credit that ends. One pair passed every line on the providers' pages, Railway Free for the app with Neon Free for the database, and the owner declined to create the two accounts, to give a third party the private source and to expose the app, so no host is used, no deployment configuration is in the repository, and a demo video in the README stands in for a live link. The documentation site is built with `make docs` and read locally with `make docs-serve`; it is not published either, since GitHub Pages from a private repository needs a paid plan and the owner kept the repository private, and [ADR-015](ADR-015-docs-stack.md) says why and how to publish it later.

### Documentation (BG-78, ADR-015)

The site is Sphinx with MyST Markdown, sphinx-autoapi, Furo and Mermaid, built with warnings as errors (`make docs`). The knowledge base is its single source: `docs/conf.py` copies this overview, the ADRs and the chapters on getting started, the game domain, the AI players, the frontend, the wire protocol and operations into the site at build time, and generates each chapter's page from its `index.md`. The API reference is generated from the docstrings of the engine, protocol, AI, server, training, SDK and MCP packages. The site is built locally and not published ([ADR-015](ADR-015-docs-stack.md)).

### Continuous integration

- `ci.yml` runs path-filtered backend, frontend and context-validation jobs (plus a contract-drift job from M2), rolled up into one required `ci-ok` check. The jobs call the same `make` targets as a developer does.
- `docs.yml` builds the Sphinx site with warnings as errors on every change. Its deploy job to GitHub Pages stays off until the repository variable `PAGES_ENABLED` is `true` ([ADR-015](ADR-015-docs-stack.md)).
- From M1, `e2e.yml` runs the Playwright tests on pull requests and every night; the nightly run also raises the property tests to 100,000 examples. From M2 it also plays the stack suite: real games in four browser profiles against the production image with PostgreSQL (`compose.e2e.yaml`).
- Dependabot keeps the dependencies current.
- Observability (structured logs and metrics) arrives in M6.

## Non-functional requirements

| Quality | Requirement | How it is met |
|---|---|---|
| Correctness | The rules are right in every position, including the bar and bear-off edge cases. | One engine; a slow reference oracle checks the fast generator; Hypothesis properties (2,000 examples in CI, 100,000 nightly); about 60 hand-verified golden positions; 100% branch coverage of the engine. |
| Fairness | A crash, a restart or a reconnect can never re-roll the dice. | Dice are events, committed before they are broadcast (ADR-004). |
| Responsiveness | Moving checkers feels instant, and bots never stall the server. | The client walks the move graph locally (ADR-003); bot policies run in a process pool with a deadline and a heuristic fallback; move generation is benchmarked from M1, and the server's command round trip, throughput, catch-up, decision deadlines and memory have numeric targets from a benchmark (the operations chapter's performance page, BG-75). |
| Reliability | Matches survive disconnects, duplicate sends, restarts and sleeping hosts. | Sequence numbers, idempotent command ids, turn ids, replay or snapshot on reconnect, lazy session rebuild and a startup sweeper (ADR-005). |
| Security | Guest sessions and bot access are protected. | Server-side session cookies (HttpOnly, Secure, SameSite=Lax) whose ids are stored hashed, an Origin allowlist on WebSockets and on unsafe cookie requests, rate-limited guest creation, bot tokens issued by the operator and stored as hashes, role checks inside the use cases, and secrets only in environment variables; there are no passwords ([ADR-010](ADR-010-guest-only-identity.md)). |
| Cost control | The Claude opponent cannot run up a bill. | The bots are hidden without an API key, while the operator's live kill switch is on, or when the day's budget in US dollars (`BG_LLM_DAILY_BUDGET_USD`, shared by every paid model) would be passed, which no call ever does; running matches fall back to the heuristic bot; each call's output is capped and its usage and cost recorded; a guest has one Claude match in progress ([ADR-014](ADR-014-claude-opponent-and-cost-controls.md), BG-65). |
| Accessibility | Everyone can play, with a mouse, by touch or with the keyboard. | Keyboard play with live-region announcements, colour-blind-safe and high-contrast themes, reduced motion, axe scans, Lighthouse at least 90 (accessibility at least 95), and points at least 24 px wide on a 390 px phone. |
| Maintainability | The code stays as the documents describe it. | Enforced boundaries (ADR-002), strict mypy and TypeScript, coverage gates (backend at least 90% with the engine at 100% branch coverage; frontend domain 95%, shared 90%, features 80%), docs built with warnings as errors. |
| Observability | An operator can follow one request, socket, match or command, and no secret reaches a log. | Structured JSON logs with request, connection, match and command ids, one request line, a redactor and a canary test (BG-73, ADR-018); `GET /metrics` with a bounded label set, an optional Prometheus and Grafana profile with alert rules, and a test that keeps them in step with the registry (BG-74). |
| Cost to run | It runs on a laptop, for free. | Docker Compose, a single instance, and no paid service required. |

## Related ADRs

### Accepted

- [ADR-001: Toolchain and workspace](ADR-001-toolchain-and-workspace.md)
- [ADR-002: Layering and package boundaries](ADR-002-layering-and-package-boundaries.md)
- [ADR-003: Server-authoritative legal-move graph](ADR-003-legal-move-graph.md)
- [ADR-004: Event-sourced match decider](ADR-004-event-sourced-match-decider.md)
- [ADR-005: Real-time protocol](ADR-005-real-time-protocol.md)
- [ADR-006: Contract code generation](ADR-006-contract-codegen.md)
- [ADR-007: SVG board with an HTML overlay](ADR-007-svg-board-html-overlay.md)
- [ADR-008: Theme system](ADR-008-theme-system.md)
- [ADR-009: Persistence and repository contract tests](ADR-009-persistence-and-contract-tests.md)
- [ADR-010: Guest-only identity](ADR-010-guest-only-identity.md)
- [ADR-011: FIBS rating for bots](ADR-011-fibs-rating-for-bots.md)
- [ADR-012: Policy/Agent split and the process pool](ADR-012-policy-agent-split-and-process-pool.md)
- [ADR-013: numpy TD training](ADR-013-numpy-td-training.md)
- [ADR-014: Claude opponent and cost controls](ADR-014-claude-opponent-and-cost-controls.md)
- [ADR-015: The documentation stack: Sphinx over the knowledge base, published only when it costs nothing](ADR-015-docs-stack.md)
- [ADR-016: Deployment: the platform stays local, and the free-host check on record](ADR-016-deployment.md) (accepted 2026-12-28 as the local-only decision)
- [ADR-017: The live arena and watch-only connections](ADR-017-live-arena-and-watch-only-connections.md)
- [ADR-018: Observability: structured logs, then metrics, nothing hosted](ADR-018-observability.md)
- [ADR-019: TD model variants: encodings, architectures, naming, and how variants are compared](ADR-019-td-model-variants.md)
