# Match Flow

A match is an event-sourced aggregate (ADR-004, `.knowledge/artifacts/architecture/ADR-004-event-sourced-match-decider.md`). Seats and the server send it **commands**; the match answers with **events**, the facts its log records; its state is the fold of those events. `MatchDecider`, in `backgammon_engine.match`, holds the rules as two pure functions: `decide(state, command)` returns the events a command causes or raises a domain error, and `evolve(state, event)` applies one event. This page explains the phases and the transition table, the commands and events, the rules the decider applies (the opening roll, turns, the doubling cube, resignations, scoring, the Crawford rule, the end of a match, money sessions and forfeits), its errors, and how it is checked.

## The decider in one minute

```python
from backgammon_engine import (
    CreateMatch,
    Dice,
    MatchDecider,
    MatchSettings,
    PlayId,
    SeatId,
    Side,
    StartGame,
    SubmitPlay,
)

decider = MatchDecider()
settings = MatchSettings(length=5, crawford=True, jacoby=False)
create = CreateMatch(settings=settings, white=SeatId("alice"), black=SeatId("bob"))
state = decider.fold(decider.decide(None, create))  # a new match, between games

events = decider.decide(state, StartGame(opening=Dice(6, 1)))  # White's 6 beats a 1
state = decider.fold(events, state)  # White plays the 6-1: AWAITING_PLAY

events = decider.decide(state, SubmitPlay(side=Side.WHITE, play_id=PlayId(5)))
state = decider.fold(events, state)  # 13/7 8/7 is recorded; Black's turn starts
```

- **Commands in, events out.** `decide` checks a command against the phase, the side that sends it and the rules, in that order, and returns a tuple of events. It changes nothing: the caller appends the events to the match's log, then folds them into the state with `fold(events, state)`.
- **A fold, from the start or from a snapshot.** `fold(log)` folds a whole log from `None`, the state before the match exists; `fold(events_after, snapshot)` folds the events recorded after a snapshot. Both give the same state, which the tests check.
- **No chance and no clock.** Dice arrive in commands, drawn by the application from its dice source, and are recorded in events before anyone sees them, so a replay never rolls again. An import contract forbids the engine to import `random`, `secrets`, `time`, `datetime` or `uuid`.
- **One decider for every match.** `MatchDecider` holds no state.

## Phases and the state diagram

A match is always in one of six phases. Before its first event, it does not exist: the state is `None`.

| Phase | What happens |
|---|---|
| `GAME_OVER` | Between games: a new match starts here, before its first game, and every finished game leads back here |
| `TURN_START` | The side on turn may roll, double or offer to resign |
| `AWAITING_PLAY` | The dice are rolled; the side on turn plays them, or offers to resign |
| `CUBE_OFFERED` | The side on turn has doubled; its opponent takes or drops |
| `RESIGN_OFFERED` | The side on turn has offered to resign; its opponent accepts or rejects |
| `MATCH_OVER` | The match is over; it accepts no command |

The diagram below is generated from the decider's transition table. An arrow joins two phases when a command leads from one to the other; its label names the commands, with the case in brackets when a command has several outcomes. `[*]` is the match before it exists, and after it is over. Either side may forfeit from every phase but `MATCH_OVER`.

```mermaid
stateDiagram-v2
    [*] --> GAME_OVER: create_match
    GAME_OVER --> GAME_OVER: start_game (a tie)
    GAME_OVER --> AWAITING_PLAY: start_game
    GAME_OVER --> TURN_START: start_game (no legal play)
    GAME_OVER --> MATCH_OVER: forfeit
    TURN_START --> AWAITING_PLAY: roll
    TURN_START --> TURN_START: roll (no legal play)
    TURN_START --> CUBE_OFFERED: offer_double
    TURN_START --> RESIGN_OFFERED: offer_resignation
    TURN_START --> MATCH_OVER: forfeit
    AWAITING_PLAY --> TURN_START: submit_play
    AWAITING_PLAY --> GAME_OVER: submit_play (last checker off)
    AWAITING_PLAY --> MATCH_OVER: submit_play (match won) or forfeit
    AWAITING_PLAY --> RESIGN_OFFERED: offer_resignation
    CUBE_OFFERED --> TURN_START: take_double
    CUBE_OFFERED --> GAME_OVER: drop_double
    CUBE_OFFERED --> MATCH_OVER: drop_double (match won) or forfeit
    RESIGN_OFFERED --> GAME_OVER: accept_resignation
    RESIGN_OFFERED --> MATCH_OVER: accept_resignation (match won) or forfeit
    RESIGN_OFFERED --> TURN_START: reject_resignation (offered before rolling)
    RESIGN_OFFERED --> AWAITING_PLAY: reject_resignation (offered after rolling)
    MATCH_OVER --> [*]
```

## The transition table

`TRANSITIONS` holds one row per outcome of a command in a phase: the phase, the command, the events it causes in order, and the phase that follows. `decide` refuses every command whose phase has no row for it (`accepted_commands(phase)`), and the tests check that every decision is exactly one row. The table below is generated from it.

| Phase | Command | Events | Next phase |
|---|---|---|---|
| no match yet | `create_match` | `MatchCreated` | `GAME_OVER` |
| `GAME_OVER` | `start_game` (a tie) | `OpeningRolled` | `GAME_OVER` |
| `GAME_OVER` | `start_game` | `GameStarted`, `OpeningRolled` | `AWAITING_PLAY` |
| `GAME_OVER` | `start_game` (no legal play) | `GameStarted`, `OpeningRolled`, `TurnPassed` | `TURN_START` |
| `GAME_OVER` | `forfeit` | `MatchForfeited` | `MATCH_OVER` |
| `TURN_START` | `roll` | `DiceRolled` | `AWAITING_PLAY` |
| `TURN_START` | `roll` (no legal play) | `DiceRolled`, `TurnPassed` | `TURN_START` |
| `TURN_START` | `offer_double` | `CubeOffered` | `CUBE_OFFERED` |
| `TURN_START` | `offer_resignation` | `ResignOffered` | `RESIGN_OFFERED` |
| `TURN_START` | `forfeit` | `MatchForfeited` | `MATCH_OVER` |
| `AWAITING_PLAY` | `submit_play` | `PlayMade` | `TURN_START` |
| `AWAITING_PLAY` | `submit_play` (last checker off) | `PlayMade`, `GameWon` | `GAME_OVER` |
| `AWAITING_PLAY` | `submit_play` (match won) | `PlayMade`, `GameWon`, `MatchWon` | `MATCH_OVER` |
| `AWAITING_PLAY` | `offer_resignation` | `ResignOffered` | `RESIGN_OFFERED` |
| `AWAITING_PLAY` | `forfeit` | `MatchForfeited` | `MATCH_OVER` |
| `CUBE_OFFERED` | `take_double` | `CubeTaken` | `TURN_START` |
| `CUBE_OFFERED` | `drop_double` | `CubeDropped`, `GameWon` | `GAME_OVER` |
| `CUBE_OFFERED` | `drop_double` (match won) | `CubeDropped`, `GameWon`, `MatchWon` | `MATCH_OVER` |
| `CUBE_OFFERED` | `forfeit` | `MatchForfeited` | `MATCH_OVER` |
| `RESIGN_OFFERED` | `accept_resignation` | `ResignAccepted`, `GameWon` | `GAME_OVER` |
| `RESIGN_OFFERED` | `accept_resignation` (match won) | `ResignAccepted`, `GameWon`, `MatchWon` | `MATCH_OVER` |
| `RESIGN_OFFERED` | `reject_resignation` (offered before rolling) | `ResignRejected` | `TURN_START` |
| `RESIGN_OFFERED` | `reject_resignation` (offered after rolling) | `ResignRejected` | `AWAITING_PLAY` |
| `RESIGN_OFFERED` | `forfeit` | `MatchForfeited` | `MATCH_OVER` |

## Commands

Every command that acts within a game names the side that sends it, which is the engine's notion of a seat. Command ids and turn ids belong to the protocol (ADR-005): the application can take a turn id from the log, such as its length when a decision was issued.

| Command | Fields | Sent by | Protocol message (BG-19) |
|---|---|---|---|
| `CreateMatch` | `settings`, `white`, `black` (opaque seat ids) | The server | REST: start a match |
| `StartGame` | `opening`: White's die, then Black's | The server, when the players are ready | `ready` |
| `Roll` | `side`, `dice` | The side on turn | `roll` |
| `SubmitPlay` | `side`, `play_id` | The side on turn | `submit_play` |
| `OfferDouble` | `side` | The side on turn | `offer_double` |
| `TakeDouble`, `DropDouble` | `side` | The doubler's opponent | `respond_double` |
| `OfferResignation` | `side`, `level` | The side on turn | `offer_resign` |
| `AcceptResignation`, `RejectResignation` | `side` | The resigning side's opponent | `respond_resign` |
| `Forfeit` | `side` | Either side, through the server: an abandon, a player leaving a money session, later a clock | None yet |

## Events

| Event | Fields | What `evolve` changes |
|---|---|---|
| `MatchCreated` | `settings`, `white`, `black` | A new match in `GAME_OVER`, with no game and no points |
| `GameStarted` | `number`, `score` (before the game), `crawford` | The finished game is cleared; the new game's number and Crawford status are recorded |
| `OpeningRolled` | `dice`, `opener` (`None` on a tie) | On a tie, nothing; otherwise the new game, on the variant's start board, the opener on turn with the opening dice: `AWAITING_PLAY` |
| `DiceRolled` | `side`, `dice` | The dice are on the board: `AWAITING_PLAY` |
| `PlayMade` | `side`, `play` (the canonical play) | The play is applied with `apply_play`; the opponent's turn starts |
| `TurnPassed` | `side` | The dice are cleared; the opponent's turn starts |
| `CubeOffered` | `side` (the doubler) | `CUBE_OFFERED` |
| `CubeTaken` | `side` (the taker) | The cube doubles and the taker owns it; the doubler rolls: `TURN_START` |
| `CubeDropped` | `side` | `GAME_OVER`; `GameWon` follows |
| `ResignOffered` | `side`, `level` | The level is recorded: `RESIGN_OFFERED` |
| `ResignAccepted` | `side` (the winner) | The level and the dice are cleared: `GAME_OVER`; `GameWon` follows |
| `ResignRejected` | `side` | The level is cleared; play resumes in `TURN_START`, or in `AWAITING_PLAY` with the same dice |
| `GameWon` | `winner`, `level`, `points` | The points are added to the winner's score: `GAME_OVER` |
| `MatchWon` | `winner` | `MATCH_OVER`, with the winner |
| `MatchForfeited` | `side` (the side that gives up) | `MATCH_OVER`, its opponent the winner; the dice and any offer are cleared, the score stays |

`evolve` checks no rule: an event is a fact. The states it builds still check their invariants, and a play is replayed with `apply_play`, so a log that `decide` could not have produced fails loudly instead of building a wrong state.

## The rules

### The opening roll

`StartGame` carries one die for each side, White's first. The side with the higher die moves first, with both dice. Equal dice are a tie: the decider records `OpeningRolled` with no opener and nothing else, the match stays in `GAME_OVER`, and the next `StartGame` rolls again, so every die drawn is in the log. A decisive roll records `GameStarted`, then `OpeningRolled`; in a variant where the opener cannot move at all, `TurnPassed` follows and its opponent's turn starts. A log with a tie therefore reads:

```text
OpeningRolled(dice=4-4, opener=None)         a tie: roll again
GameStarted(number=1, score=0-0, crawford=none)
OpeningRolled(dice=6-2, opener=White)        White opens, playing 6-2
```

### Turns and plays

On its turn, before rolling, a side may roll, double or offer to resign. `Roll` records `DiceRolled`; if the roll allows no move (a dance, a blocked position), `TurnPassed` follows at once and the opponent's turn starts. Otherwise the side chooses its play with `SubmitPlay(play_id)`: the id is the play's index in `legal_plays()`, which is also its leaf's id in the turn's legal-move graph (see the [legal-move graph](04-legal-move-graph.md) page). An id outside the list raises `UnknownPlayError`. The decider records the canonical play, never the order in which the player moved the checkers. A roll with a single legal play still waits for `SubmitPlay`: playing forced moves is the interface's job.

### The doubling cube

- **Who may double.** The side on turn, before rolling, when the cube is centred or its own, outside the Crawford game, and when twice the cube's value is at most the match's maximum: 64 unless the settings say otherwise (`DEFAULT_MAX_CUBE`, the highest face of a physical cube); a maximum of 1 turns doubling off.
- **Take.** The cube doubles and the taker owns it; the doubler, still on turn, rolls. Only the owner may double next.
- **Drop.** The doubler wins the game at the cube's value before the double, as a single game.
- Beavers and automatic doubles are not part of the rules; they can come later as new commands, events and rows.

### Resignations

A side offers to resign on its own turn, at a level: a single game, a gammon or a backgammon. It may offer before rolling, or after, in which case the dice stay on the board while the offer is pending. The opponent accepts, and wins the game at that level, or rejects, and play resumes where it stopped: before rolling, or with the same dice, which are never rolled again. A side may offer again after a rejection.

### Scoring

| The game ends when | Level | Points |
|---|---|---|
| The winner bears off its last checker | Single if the loser has borne a checker off; backgammon if not and it still has one on the bar or in the winner's home board; gammon otherwise | The cube's value times 1, 2 or 3 |
| A double is dropped | Single | The cube's value before the double |
| A resignation is accepted | The level offered | The cube's value times 1, 2 or 3 |

Under the Jacoby rule, in a money game that uses it, a gammon or a backgammon counts as a single game while the cube is centred, whatever ended the game. `win_level(board, winner)` and `game_points(settings, cube, level)` compute these. `GameWon` records the level and the points, so a log says, for example, that a gammon scored 1 point under the Jacoby rule.

### The Crawford rule

In a match played with the Crawford rule, the game that starts after a side first reaches one point from victory is the Crawford game: nobody may double. Every later game is post-Crawford, and the cube is back, even when the other side reaches the same score. Each game's status (`CrawfordStatus.NONE`, `CRAWFORD` or `POST_CRAWFORD`) is decided when it starts and recorded in `GameStarted`. A one-point match, a match without the rule and a money game never have a Crawford game.

### The end of a match, money sessions and forfeits

- **A match** ends when a side's score reaches its length: `MatchWon` follows `GameWon`. Points beyond the length are kept, so a gammon at 4-4 in a 5-point match ends it 6-4.
- **A money session** has no length: each game settles its points and the score keeps each side's total, so it never ends by points.
- **A forfeit** ends either, from any phase but `MATCH_OVER`, and from either side: the opponent wins, the score stays as it was, and the dice and any pending offer are cleared.

## State and its invariants

`MatchState` holds the settings, the phase, the score and the game (see the [engine vocabulary](01-engine-vocabulary.md)), plus what the decider records: `game_number` (from 1; 0 before the first game), `crawford` (the game's Crawford status), `resignation` (the level of a pending offer) and `winner` (once the match is over). Building one checks that:

- the game has dice while a play is awaited, keeps them at most while a resignation offered after rolling is pending, and has none in any other phase;
- a turn, a play, a double or a resignation has a game in progress;
- a resignation level is recorded exactly while a resignation is pending, and a winner exactly once the match is over;
- the game number is not negative;
- a Crawford or post-Crawford game belongs to a match with the Crawford rule, and the cube stays centred at 1 in the Crawford game;
- the board belongs to the match's variant, and the cube does not pass the maximum.

## Errors

Every refusal is an engine error with a message that names the command, the phase or the side, and what is allowed. The server maps each class to an error code (BG-24).

| Error | Raised when | Example message |
|---|---|---|
| `WrongPhaseError` | The phase does not accept the command | `offer_double is not accepted in AWAITING_PLAY, which accepts forfeit, offer_resignation or submit_play` |
| `WrongSideError` | The side may not act now | `Black cannot roll: it is White's turn` |
| `UnknownPlayError` | A play id names no legal play of the roll | `no legal play has id 10: the 10 legal plays of this roll are numbered 0 to 9` |
| `CrawfordCubeError` | A double in the Crawford game | `nobody may double in the Crawford game` |
| `CubeOwnerError` | A double from the side that does not own the cube | `Black owns the cube at 2, so only Black may double it` |
| `CubeLimitError` | A double above the match's maximum | `the cube is at 64: doubling it would pass this match's maximum of 64` |

`WrongPhaseError`, `WrongSideError` and the three cube errors are `IllegalCommandError`s, the cube errors through `CubeUnavailableError`; `UnknownPlayError` is a lookup error, shared with the legal-move graph.

## How it is checked

- **Unit tests, rule by rule.** The opening roll and its ties, turns that pass, play ids, every cube rule, every level of resignation, before and after rolling, the scoring and points tables, the Crawford statuses, money sessions and forfeits.
- **The table, exhaustively.** A real state in each phase (two for a pending resignation) against each of the eleven commands: the commands the table lists succeed, the others raise `WrongPhaseError`; and one scenario for each of the 24 rows, whose events and next phase must be exactly the row's.
- **Scripted matches.** Three complete matches worked out by hand, with scripted dice: a 3-point match through its Crawford and post-Crawford games, a 1-point match ended by resignations, and a money session under the Jacoby rule. Each log folds back to the final state.
- **A stateful property.** A Hypothesis `RuleBasedStateMachine` plays match after match, short matches and money sessions on small variants and on the standard board, with dice drawn by Hypothesis. After every command it checks that the command is a row of the table, the rules against a shadow model that states them independently (the points of every game, the Crawford sequence, when a turn passes), and the invariants: scores never decrease, the cube stays a power of two within the maximum, dice are on the board exactly when they should be, and a match is over exactly when a side reaches its length or someone forfeits. It also checks that every command the rules forbid is refused with the right error. When a match ends, its whole log, folded from the start or from a snapshot halfway through, must give the live state. It runs a twentieth of the profile's examples, 100 steps each: 25 locally, 100 in CI (about 8 seconds with coverage) and 5,000 at night.
- **This page.** The diagram and the table above are generated by `backend/engine/tests/match_flow_page.py`; a test fails when they drift from the decider's table, and running that module rewrites them.
