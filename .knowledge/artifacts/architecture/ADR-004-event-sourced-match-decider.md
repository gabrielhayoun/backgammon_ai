# ADR-004: Event-sourced match decider

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (why the decider lives in the engine), [ADR-003](ADR-003-legal-move-graph.md) (what a play is), [ADR-005](ADR-005-real-time-protocol.md) (how events reach clients); ADR-009 (persistence and contract tests, planned)

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Context

A match is long-lived and stateful. It runs over several games, with a doubling cube, the Crawford and post-Crawford games, the Jacoby rule in money games, resignations at three levels, and scoring that depends on all of them. Two seats, spectators, bots and later clocks act on it.

The platform needs more than the current state:

- **Fairness across restarts.** If the server restarts between rolling the dice and showing them, it must not roll again; otherwise a crash or a reconnect could be used to fish for better dice.
- **Reconnection.** A client that drops must catch up on exactly what it missed.
- **Replays and analysis.** The replay scrubber, the win-probability chart and match history need every step.
- **Training data.** Games between people and bots are examples for the AI.
- **Testability.** The match rules should be checkable with deterministic and stateful property tests.

A mutable state object updated by ad hoc handlers loses the history, and lets impossible transitions slip in, such as doubling after rolling or offering the cube in the Crawford game.

## Decision

Model the match as an event-sourced aggregate, driven by a pure decider in the engine.

1. **Phases and a transition table.** A match is always in one phase: `TURN_START`, `AWAITING_PLAY`, `CUBE_OFFERED`, `RESIGN_OFFERED`, `GAME_OVER` or `MATCH_OVER`. A transition table, held as data, says which commands each phase accepts and which phase follows. The state diagram in the docs is generated from the same table.
2. **A `MatchDecider` with two pure functions.**
   - `decide(state, command)` checks a command against the phase, the seat and the rules, and returns the events it causes, or raises a domain error.
   - `evolve(state, event)` applies one event and returns the next state. It never validates and never fails, because events are facts.
   - The current state is the fold of `evolve` over the match's events.
3. **Domain events**, named in the past tense, immutable, and numbered per match by a gap-free `seq` (see the table below).
4. **Dice are events.** Randomness enters only through a dice source injected into the application layer: unpredictable in production, seeded in tests and in the arena. The drawn dice travel in the command, `decide` records them in `OpeningRolled` or `DiceRolled`, and the events are committed before anyone sees the result. `evolve` never rolls, so a restart replays the same dice.
5. **One command, one unit of work:** load the latest snapshot, decide, append the events with the expected version (together with the snapshot, read models and rating changes), commit, then publish.
6. **Snapshots are mementos.** A snapshot is the folded state at a known `seq`, stored with the match so that loading is cheap. It is only a cache: folding the whole log must give the same state, and the tests check it.
7. **One log, many uses.** Replays fold the log up to any `seq`; reconnecting clients receive the events after the last `seq` they saw (ADR-005); match history, read models and training exports are built from the same events.
8. **Beavers are deferred.** The cube supports offer, take and drop. Beavers and raccoons can come later as new commands, events and table rows, without changing the existing ones.

The decider's shape, for illustration:

```python
class MatchDecider:
    def decide(self, state: MatchState, command: Command) -> tuple[Event, ...]: ...
    def evolve(self, state: MatchState, event: Event) -> MatchState: ...


state = functools.reduce(decider.evolve, events, initial_state)
```

The events:

| Event | What it records |
|---|---|
| `MatchCreated` | The settings (match length or money game, Crawford, Jacoby, maximum cube) and the two seats |
| `GameStarted` | A new game within the match, with the score before it |
| `OpeningRolled` | The opening roll, which decides who moves first and gives that player's first dice |
| `DiceRolled` | The dice of a normal turn |
| `PlayMade` | The chosen play: a leaf of the turn's graph (ADR-003) |
| `TurnPassed` | A turn that ended without a play, because the roll allowed no move |
| `CubeOffered`, `CubeTaken`, `CubeDropped` | A double and the answer to it |
| `ResignOffered`, `ResignAccepted`, `ResignRejected` | A resignation at a given level (single, gammon or backgammon) and the answer to it |
| `GameWon` | The winner, the level won and the points scored |
| `MatchWon` | The end of the match |
| `MatchForfeited` | A match that ended by forfeit rather than by play |

An excerpt of the transition table (the full table lives in the engine):

| Phase | Command | Events | Next phase |
|---|---|---|---|
| `TURN_START` | `roll` | `DiceRolled`, followed by `TurnPassed` when no move is possible | `AWAITING_PLAY`, or the opponent's `TURN_START` after `TurnPassed` |
| `TURN_START` | `offer_double` | `CubeOffered` | `CUBE_OFFERED` |
| `AWAITING_PLAY` | `submit_play` | `PlayMade`, plus `GameWon` (and `MatchWon`) when the play bears off the last checker | The opponent's `TURN_START`, or `GAME_OVER` or `MATCH_OVER` |
| `CUBE_OFFERED` | `respond_double` (take) | `CubeTaken` | `TURN_START` (the doubler rolls) |
| `CUBE_OFFERED` | `respond_double` (drop) | `CubeDropped`, `GameWon` | `GAME_OVER` or `MATCH_OVER` |

## Rationale

- **A game is already a sequence of facts.** Backgammon has always been recorded as a list of rolls and moves; event sourcing makes that record the source of truth instead of a by-product.
- **Purity keeps the engine testable.** `decide` and `evolve` do no I/O and hold no clock or random generator, so a stateful Hypothesis test can drive random valid commands and check that folding the events gives the live state.
- **A table instead of scattered conditions.** Legal transitions are reviewable in one place, tests can cover every pair of phase and command, and the docs diagram cannot drift from the code. It is the State pattern expressed as data, instead of a class per phase.
- **Dice as events** make "never re-roll" a property of the design rather than a promise of the code.
- **Alternatives considered:**
  - *A row holding the current state, updated in place:* the simplest option, but it loses the history, turns reconnects into a diffing problem, and needs a separate mechanism to protect the dice.
  - *A dedicated event store or message log:* another service to run and pay for, against the single-instance, free-hosting goal. A PostgreSQL table with unique `(match_id, seq)` and `(match_id, cmd_id)` constraints does the job (ADR-009, planned).

## Consequences

### Positive

- A restart never re-rolls, and replays, reconnects, history and training data all come from one source.
- Tests are deterministic, because dice come from a seeded source.
- The state diagram in the docs is generated, so it is always current.
- New rules (beavers, clocks, variants) extend the table and the event list without rewriting what exists.

### Negative

- Events are stored for good, so changing their shape needs versioning and upcasting of old events.
- There are more concepts than with a plain state row: commands, events, `evolve`, snapshots.
- Snapshots must stay consistent with the log, which is why a test compares them.
- Without snapshots, folding long matches would be slow.

### Neutral

- Read models (match lists, history, ratings) are updated in the same transaction as the events, so there is no eventual consistency to handle for now.
- The match aggregate lives in the engine; persistence of the log is an adapter in the server (ADR-002).

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **Y235-EVENT-SOURCING**: the match is an append-only event log, and its state is derived from it.
- **Y222-COMMAND-PATTERN**: what a seat wants to do arrives as a command object that `decide` validates.
- **Y228-MEMENTO-PATTERN**: snapshots capture the folded state and restore it.
- **Y225-STATE-PATTERN**: the phase decides which commands are accepted, through a table.
- **Y105-OPEN-CLOSED**: beavers, clocks and variants add rows and events instead of editing existing ones.
- **Y103-DEPENDENCY-INJECTION**: the dice source is injected, so tests and the arena run with seeded dice.
- **Y414-PROPERTY-TESTING**: a stateful Hypothesis test drives the decider.
- **PY301-FROZEN-DATACLASSES**: commands, events and states are frozen.
- **PY302-PURE-FUNCTIONS**: `decide` and `evolve` are pure.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **PZ115-DATACLASS-WITH-BEHAVIOR**: events and states are plain data; the behaviour lives in the decider class.
- **PZ201-GLOBAL-STATE**: no global random generator; dice come from the injected source.

## References

- `backend/engine/src/backgammon_engine/match/` (from M1)
- [Event Sourcing, by Martin Fowler](https://martinfowler.com/eaaDev/EventSourcing.html)
- [Functional Event Sourcing Decider, by Jérémie Chassaing](https://thinkbeforecoding.com/post/2021/12/17/functional-event-sourcing-decider)
