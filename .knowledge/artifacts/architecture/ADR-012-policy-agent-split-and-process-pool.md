# ADR-012: Policy/Agent split and the process pool

**Status**: Accepted

**Date**: 2026-12-24

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (the server's application imports only the agent contract), [ADR-003](ADR-003-legal-move-graph.md) (a bot names its play by its id), [ADR-004](ADR-004-event-sourced-match-decider.md) (the decider checks every command, and randomness enters from outside the rules), [ADR-005](ADR-005-real-time-protocol.md) (bot decisions come back through the match's queue); ADR-014, Claude opponent and cost controls (planned, BG-34), builds on this contract

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-20/spec.md`, `.knowledge/artifacts/tickets/BG-20/plan.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md` (Decision 12 and the open question on resignation answers)

## Context

The built-in bots are pure Python and bound by the CPU. A random bot answers in microseconds, the heuristic and PubEval bots in milliseconds, an n-ply search (M3) may think for a second or more, and the TD-Gammon network (M4) evaluates every legal play. The server is a single asyncio process (ADR-005): every millisecond a bot thinks on the event loop is a millisecond every other match waits.

The same bots also run where asynchronous code is pure overhead: the offline arena (BG-31), the search that calls an evaluator thousands of times, and the training loop. Threads do not help: pure Python code holds the global interpreter lock, so a thinking bot would still slow the loop down.

Whatever happens inside a bot, a match must go on: each decision has a deadline, and a failing or slow bot is replaced by a fallback (FR-303). Other opponents are not CPU-bound at all: the Claude opponent (BG-34) waits on the network and is asynchronous by nature.

Finally, the blueprint left one question open: the `Policy` interface has no method to answer a resignation offer, so how does a policy bot answer one?

## Decision

1. **Two contracts, never mixed** (PZ113).
   - A **`Policy`** is synchronous and CPU-only. It answers three questions: which legal play to make (`choose_play`), whether to double before rolling (`cube_action`), and whether to take or drop a double (`respond_double`). It is asked only when there is a real choice. The arena, the search and the training loop call policies directly.
   - An **`Agent`** is the asynchronous seat contract: `decide(DecisionRequest)` returns a `Decision`. The server's match sessions (BG-22) call agents and nothing else.
   - A policy becomes an agent through `PolicyAgent`. An opponent that waits on I/O, such as Claude, implements `Agent` directly.
2. **One vocabulary for decisions.** A `DecisionRequest` is built from the match state by `pending_decision`. It holds the match, and from it the kind of decision, the side that owes it, the actions allowed and, for a play, the legal plays numbered by their play ids (ADR-003). A `Decision` is one of those actions, with a play id when it plays. `to_command` turns a decision into the engine command, and the decider still checks every command (ADR-004).

   | Kind | Owed by | Actions | Phase of the match |
   |---|---|---|---|
   | `roll` | the side on turn | roll, or double first when the cube may be turned | `TURN_START` |
   | `play` | the side on turn | play one of the legal plays | `AWAITING_PLAY` |
   | `respond_double` | the opponent of the doubler | take or drop | `CUBE_OFFERED` |
   | `respond_resign` | the opponent of the resigning side | accept or reject | `RESIGN_OFFERED` |

3. **Policies are values.** A policy must be picklable, and its decisions may depend only on its configuration and the request. A worker decides with a copy of the policy, so any state a policy changed while deciding would be lost. Randomness comes from an injected, seeded source, drawn per request: the random bot draws a key from its source once, then derives each choice from that key and the request.
4. **`PolicyAgent` runs a policy away from the event loop, within a deadline.**
   - Forced decisions (a single legal play, or a roll when the cube may not be turned) and resignation answers are decided in-process at once: they need no policy.
   - Every other decision goes to the process pool, under the agent's deadline.
   - When the deadline passes, a worker dies, the policy raises, the policy's answer is not allowed, the policy cannot be pickled or the pool is closed, the agent returns its **fallback policy's** decision. The fallback runs in-process, on the event loop, so it must be fast: the heuristic bot in production (BG-32), the random bot in tests. Every fallback is logged.
5. **One pool per server process.**
   - `PolicyPool` wraps a `ProcessPoolExecutor` with the **spawn** start method, sized to the machine's cores by default. Workers start on first use.
   - The composition root creates it once, every `PolicyAgent` shares it, and it is closed at shutdown, which stops every worker.
   - **Recovery.** A worker that crashed leaves the executor broken, and a decision that missed its deadline after it had started leaves its worker busy, perhaps forever. In both cases the pool switches to a new executor at once and stops the old one, killing its workers. Decisions still running on the old executor fail, and their agents fall back. A decision that missed its deadline while still queued is dropped, and nothing else is touched.
6. **Resignation answers** (the blueprint's open question). A policy bot accepts a resignation offer when it is worth at least as much as the most the bot could still win by playing on, with the cube as it stands; in a match, points beyond those the bot needs to win the match do not count. Otherwise it rejects.
   - The most it could still win comes from the board. It is a single game once the loser has borne off a checker. It is a backgammon while the loser has a checker on the bar or in the winner's home board, or while the two sides are still in contact, since a hit could still send a checker back. Otherwise it is a gammon.
   - The rule needs no policy, so it lives beside `Policy` rather than in it, and every policy bot shares it. Policy bots never offer to resign.
7. **Boundaries.**
   - The server's `application/` imports only `backgammon_ai.agent` and `backgammon_ai.decisions` (ADR-002).
   - The composition root and `infrastructure/` create the pool, the policies and the agents.
   - Two import-linter contracts enforce this: the contract modules (`agent`, `decisions`, `errors`, `policy`, `resignation` and the policies) never import the pool, `asyncio`, `concurrent` or `multiprocessing`; and the AI package never imports the protocol, the server, a web or database framework, or the Anthropic SDK, which arrives with its `llm` extra (BG-34).

A decision that needs a policy, and its fallback:

```mermaid
sequenceDiagram
    participant S as MatchSession (BG-22)
    participant A as PolicyAgent
    participant P as PolicyPool
    participant W as Worker process

    S->>A: decide(request)
    A->>P: decide(policy, request, deadline)
    P->>W: policy and request, pickled
    W-->>P: decision
    P-->>A: decision
    A-->>S: decision
    Note over A,W: on a deadline, a crash or an error, the pool raises; when needed it replaces its executor
    A-->>S: the fallback policy's decision, decided in-process
```

## Rationale

- **The loop stays free.** Policies run in other processes, so no amount of thinking blocks the event loop, and the GIL does not matter.
- **One implementation for every use.** The arena, the search and the training loop call the same synchronous policies, without an event loop or a process pool.
- **Every path ends in a legal decision.** Requests carry the allowed actions and the legal plays, a policy's answer is checked against them, and every failure has a fallback, so a match never waits longer than its bot's deadline.
- **Spawn everywhere.** Spawned workers start from a clean interpreter on every platform; forking a process that runs an event loop and executor threads is unsafe, and Python 3.12 warns about it.
- **Replacing the executor is the only way to reclaim a stuck worker.** The standard executor cannot stop one worker, and a timed-out task keeps running. Replacing the executor reclaims the worker at once, and stopping the old one means a stuck policy can never block shutdown.
- **Stateless policies.** They are what makes a worker's copy as good as the original, and a seeded run reproducible whether the policy runs in-process or in a worker.
- **A resignation rule that cannot lose points.** Accepting gives at least the best result the board still allows, so the rule never accepts less than the bot could win. It is cheap, deterministic, and the same for every policy bot.
- **Alternatives considered:**
  - *One asynchronous interface for everything* (blueprint option A): it mixes synchronous and asynchronous code, and slows the offline loops.
  - *Threads* (option B): the GIL serialises pure Python work.
  - *A pool per agent:* it wastes processes and spawn time, and cannot bound the CPU the bots use together.
  - *Letting timed-out tasks finish:* a policy stuck in a loop would hold its worker forever and hang shutdown.
  - *`max_tasks_per_child`:* it recycles a worker after a number of tasks, never a stuck one.
  - *A hand-written pool with one pipe per worker:* it could kill only the stuck worker, but it would reimplement what the standard executor does well.
  - *Resignation answers:* always rejecting leaves people no way to concede against a bot; always accepting lets anyone save a gammon by offering a single game; a `respond_resign` method on `Policy` widens every policy for a rare decision that no evaluator can judge until the TD network gives gammon chances (M4).

## Consequences

### Positive

- Bot thinking never blocks the server, and every decision arrives within its deadline, from the policy or from the fallback.
- Policies are plain synchronous classes, easy to test and to reuse offline.
- The pool heals itself after a crash or a stuck policy, and shutdown never waits for a bot.
- The server's application layer depends on two small modules, not on the process machinery.

### Negative

- Policies must be picklable and stateless, which rules out caching state between decisions in the policy itself.
- Spawning costs start-up time once per worker, and again after each failure that replaces the executor.
- A failure that replaces the executor also stops the decisions running beside it, which fall back.
- The fallback runs on the event loop, so it must stay fast.
- Python 3.13's executor has no public way to stop its workers, so the pool reads the executor's private process list; Python 3.14 adds `terminate_workers()`.
- The resignation rule is conservative: while the sides are in contact, a bot accepts only a backgammon resignation, even when a backgammon is unlikely.

### Neutral

- ADR-014 decides how the Claude opponent answers cube and resignation decisions; it can reuse this vocabulary and the resignation rule.
- When the TD network can estimate gammon chances (M4), a new ADR may replace the resignation rule with an evaluation.
- Agents never offer to resign or forfeit: those remain seat actions of people and external bots.

## Related Guidelines

**Guidelines (Y###, PY###) - what to follow:**

- **PY102-USE-PROTOCOLS**: `Policy` and `Agent` are `typing.Protocol`s.
- **Y101-INTERFACE-SEGREGATION**: a synchronous contract for computing, an asynchronous one for seats, and no resignation method that every policy must implement.
- **Y103-DEPENDENCY-INJECTION**: the pool, the fallback, the deadline and the random source are injected.
- **Y205-OBJECT-POOL**: one pool of worker processes is shared by every bot.
- **Y220-STRATEGY-PATTERN**: policies are interchangeable strategies behind one interface.
- **PY302-PURE-FUNCTIONS**: a policy's decision depends only on its configuration and the request.

**Anti-patterns (Z###, PZ###) - what to avoid:**

- **PZ113-MIXED-SYNC-ASYNC**: no interface is both synchronous and asynchronous.
- **PZ201-GLOBAL-STATE**: no module-level random generator; randomness is injected.
- **Z100-TIGHT-COUPLING**: match sessions know the `Agent` protocol, never a policy or the pool.

## References

- `backend/ai/src/backgammon_ai/` and `.knowledge/03-ai/`
- [concurrent.futures: ProcessPoolExecutor](https://docs.python.org/3/library/concurrent.futures.html#processpoolexecutor)
- [multiprocessing: contexts and start methods](https://docs.python.org/3/library/multiprocessing.html#contexts-and-start-methods)
