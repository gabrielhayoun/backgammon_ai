# Agent Contracts

Bots play in two very different settings. In the server, a bot is a seat in a live match, and its thinking must never block the event loop that serves every other match. Offline, in the arena, in searches and in training, a bot is called millions of times in tight loops, where asynchronous code would only slow it down. `backgammon_ai` therefore has two contracts, which never mix synchronous and asynchronous code, and one vocabulary of decisions that both speak (ADR-012, in `.knowledge/artifacts/architecture/`). This page describes them, the rule by which policy bots answer resignation offers, and the first bot. The [process pool](02-process-pool.md) page explains how a policy runs as a seat.

## Two contracts

| Contract | Kind | Methods | Called by |
|---|---|---|---|
| `Policy` | synchronous, CPU-only | `choose_play(request) -> PlayId`, `cube_action(request) -> CubeAction`, `respond_double(request) -> DoubleResponse` | the arena, searches and training directly; the server through `PolicyAgent` |
| `Agent` | asynchronous | `decide(request) -> Decision` | the server's match sessions, for every bot seat |

- **A `Policy`** computes. It answers three questions: which legal play to make, whether to double before rolling (`DOUBLE` or `ROLL`), and whether to take or drop a double (`TAKE` or `DROP`). It is asked only when there is a real choice: never for a forced decision, and never to answer a resignation offer, which every policy bot answers by the same rule (see below). A policy must be picklable, and its decisions may depend only on its configuration and the request, because the server runs it on a copy in another process.
- **An `Agent`** is a seat. The match session asks it for a decision and awaits the answer. `PolicyAgent` turns any policy into an agent; an opponent that waits on the network, such as the Claude opponent (BG-34), implements `Agent` directly.

Both are `typing.Protocol`s. The package's own classes subclass them explicitly and mark their methods with `@typing.override`, so that the type checker checks each class where it is defined; other implementations may simply provide the methods. The server's application layer imports only `backgammon_ai.agent` and `backgammon_ai.decisions`, and an import contract keeps those modules, and the policies, free of the process machinery.

## The decision vocabulary

A match awaits a seat's decision in four of its six phases, one kind of decision each:

| Kind | Phase of the match | Owed by | Actions |
|---|---|---|---|
| `roll` | `TURN_START` | the side on turn | `roll`, or `double` first when the cube may be turned |
| `play` | `AWAITING_PLAY` | the side on turn | `play`, with the id of one of the legal plays |
| `respond_double` | `CUBE_OFFERED` | the opponent of the doubler | `take` or `drop` |
| `respond_resign` | `RESIGN_OFFERED` | the opponent of the resigning side | `accept` or `reject` |

The names mirror the client messages of the real-time protocol (ADR-005).

- **`DecisionRequest`** holds the match state, the actions allowed now (`options`) and, for a play, the legal plays in the order of `legal_plays()`, so that a play's id is its index (ADR-003). Its `kind`, its `side` and its `game` come from the state, so they cannot contradict it. Building one checks that the match has a game in progress, that its phase awaits a seat, that the options fit the kind (a roll request may leave out `double`, nothing else), and that only a play request lists plays.
- **`Decision`** is one action, with a play id exactly when it plays, and optionally a `Comment` (BG-66): one line of plain text of a kind (`comment`, `analysis` or `notice`) that the seat says about its decision. No policy sets it: the Claude agent fills it from its call, a seat wrapper adds a network bot's analysis or a metered seat's notice, and the server cleans, stores and shows it. It never changes what the decision means.
- **`request.allows(decision)`** tells whether a decision answers a request, and `check_decision` raises `InvalidDecisionError` with a message that says what was allowed.

Every decision stands for one command of the match decider, which checks it again (ADR-004):

```mermaid
flowchart LR
    state["Match state"]
    request["DecisionRequest"]
    seat["Agent or Policy"]
    decision["Decision"]
    command["Engine command"]
    decider["MatchDecider"]
    state -->|pending_decision| request
    request --> seat
    seat --> decision
    decision -->|to_command| command
    command --> decider
    decider -->|events, folded| state
```

### Building requests

`pending_decision(state)` builds the request a match awaits, and asks the engine rather than repeating a rule:

- the plays of a play request are `legal_plays(board, side, dice)`;
- a roll request allows `double` only if the decider would accept an `OfferDouble` from the side on turn. It refuses one in the Crawford game, when the opponent owns the cube, and when doubling would pass the match's maximum (a maximum of 1 turns doubling off);
- it returns `None` before the first game, between games and once the match is over, when the next step belongs to the match itself: the next game starts with an opening roll that the server draws.

`forced_decision(request)` returns the only decision a request allows (a roll when the cube may not be turned, or the single legal play of a roll), or `None`. Forced decisions never reach a policy, a process pool or a language model.

`to_command(request, decision, roll=...)` returns the decision's command, from the side that owes it: `Roll`, `OfferDouble`, `SubmitPlay`, `TakeDouble`, `DropDouble`, `AcceptResignation` or `RejectResignation`. It calls `roll()` only for a roll, so the caller's dice source is drawn exactly when needed. The session (BG-22) may instead hand a roll to its roll use case, which draws the dice itself.

### From a policy to a decision

`policy_decision(policy, request)` is how a policy bot answers any request: the forced decision if there is one; the resignation rule for `respond_resign`; otherwise the matching method of the policy, whose answer must be one the request allows, or `InvalidDecisionError` is raised. The arena runs it in-process, the pool's workers run it on their copy of the policy, and `PolicyAgent` runs it for its fallback.

A whole match between two policies is this loop; the [arena](04-arena.md) runs it one money game at a time:

```python
state = decider.fold(decider.decide(None, create_match))
while state.phase is not Phase.MATCH_OVER:
    request = pending_decision(state)
    if request is None:
        command = StartGame(opening=dice.roll())
    else:
        policy = white if request.side is Side.WHITE else black
        command = to_command(request, policy_decision(policy, request), roll=dice.roll)
    state = decider.fold(decider.decide(state, command), state)
```

## Resignation answers

`Policy` has no method to answer a resignation offer: no policy can judge one before the TD network estimates gammon chances (M4). Every policy bot answers by one rule instead (ADR-012):

> Accept an offer worth at least as much as the most the bot could still win by playing on, with the cube as it stands; in a match, count only the points the bot still needs. Otherwise reject it.

The most a side could still win, `best_reachable_level(board, winner)`, comes from the board alone:

| Board | Best reachable level |
|---|---|
| The loser has borne off a checker | a single game |
| The loser has a checker on the bar or in the winner's home board | a backgammon |
| The sides are still in contact: one side's rearmost checker has opposing checkers ahead of it, so a hit could still send a checker back | a backgammon |
| Otherwise: the sides have passed each other, and the loser has borne nothing off | a gammon |

Both the offer and the best level are valued by the engine's `game_points`, so the cube's value and the Jacoby rule count; in a match, both are capped at the points the bot needs, so an offer that wins the match is always accepted. Accepting therefore never gives less than the best result the board still allows. Some consequences:

- once the loser has borne off a checker, any offer is accepted;
- in a race where the loser has borne nothing off, a single game is rejected and a gammon accepted;
- while the sides are in contact, only a backgammon is accepted, however unlikely one is: the rule is conservative, and the TD network may refine it in M4;
- in a money game with the Jacoby rule and a centred cube, every level is worth one cube, so every offer is accepted.

Policy bots never offer to resign themselves, and agents never forfeit.

## The random bot

`RandomPolicy(rng)` plays a legal play picked uniformly at random. Its randomness comes from an injected `random.Random`, so a seeded source gives reproducible play. It draws one 64-bit key from that source when it is built, then picks each play with a generator seeded by the key and the `repr` of the match state, which lists every field of the match. A string seed is hashed with SHA-512, the same way in every process.

This makes it stateless. A policy that advanced its own generator would advance only the copy in a worker, so every pooled decision would start from the same state and repeat the same choice. Instead, the same seed gives the same choices in-process and in a worker, and a state that recurs exactly (same board, dice, cube, score and game number) gets the same play again.

It never doubles and always takes, so its games are decided on the board: a calm first opponent for people, and a baseline that every other bot must beat.

## How it is tested

- **Unit tests** build real states by running commands through the decider, and hand-built states for positions an opening cannot reach quickly. They cover each rule of the requests and decisions, every phase of `pending_decision` (the cube available, and refused for each reason), forced decisions, every command `to_command` returns, the resignation rule across levels, cubes, scores and the Jacoby rule, and `policy_decision` with scripted policies, including policies that raise or answer wrongly.
- **Random walks** (Hypothesis) play matches step by step, drawing the dice and one allowed action at each step (doubles, takes and drops included), and offering a resignation now and then. At every step, every allowed decision's command is accepted by the decider, `double` is allowed exactly when the decider accepts a double, a play id past the last is refused by both, forced decisions are allowed, and the random bot's decision is allowed. A second property plays whole matches between random bots, which always end.
- **The random bot's own tests** check that the same seed gives the same choices, that each of the ten plays of 6-1 at the start is chosen 200 ± 60 times over 2,000 seeds, that a pickled copy decides the same, and that it never doubles and always takes.
