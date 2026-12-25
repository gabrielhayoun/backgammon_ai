# Process Pool

A policy is pure Python and bound by the CPU. Run on the server's event loop, it would stall every match while it thinks, and a thread would not help, because pure Python code holds the global interpreter lock. `PolicyAgent` therefore runs its policy in worker processes, through a `PolicyPool`, within a deadline, and falls back to another policy whenever the pool cannot answer in time (ADR-012, in `.knowledge/artifacts/architecture/`). This page explains how a decision travels, what happens when something goes wrong, how the pool heals, how to wire it, and how it is tested. The decisions themselves are described on the [agent contracts](01-agent-contracts.md) page.

## A decision in the pool

`PolicyAgent.decide(request)` takes one of three paths:

1. **A forced decision** (a single legal play, or a roll when the cube may not be turned) is returned at once, in-process.
2. **The answer to a resignation offer** is decided at once, in-process, by the rule every policy bot shares.
3. **Every other decision** goes to the pool. The pool submits `policy_decision(policy, request)` to a `ProcessPoolExecutor`, which pickles the function, the policy and the request for a worker. It then awaits the result with `asyncio.wait_for`, within the agent's deadline. The event loop serves other matches meanwhile.

```mermaid
sequenceDiagram
    participant S as MatchSession
    participant A as PolicyAgent
    participant P as PolicyPool
    participant W as Worker process

    S->>A: decide(request)
    alt forced, or a resignation offer
        A-->>S: decision, decided in-process
    else the policy must choose
        A->>P: decide(policy, request, deadline)
        P->>W: policy_decision, policy and request, pickled
        W-->>P: decision
        P-->>A: decision
        A-->>S: decision
    end
```

Workers are **spawned**, not forked: each starts from a fresh interpreter, which behaves the same on macOS, Linux and in Docker, and is safe in a process that runs threads. They start on first use, so the first decision on a fresh executor also pays for a worker's start-up, about 0.2 s on a laptop and more under load. Deadlines are seconds, not milliseconds, for that reason.

## Deadlines and fallbacks

Whatever goes wrong, the agent answers with its **fallback** policy's decision, decided in-process, and logs a warning that names the policy and the reason. The match never waits longer than the deadline, plus the fallback's own time.

| What happens | The pool raises | The pool's executor |
|---|---|---|
| The deadline passes while the decision runs in a worker | `DeadlineExceededError` | replaced, and the old one stopped |
| The deadline passes while the decision is still queued | `DeadlineExceededError` | unchanged: the decision is dropped |
| A worker process dies | `WorkerLostError` | replaced, and the old one stopped |
| The policy raises, or answers what the request does not allow | `PolicyFailedError` | unchanged: the worker survives |
| The policy cannot be pickled | `PolicyFailedError` | unchanged |
| The pool is closed | `PoolClosedError` | none |

All of them are `PolicyPoolError`s, the one family `PolicyAgent` catches. A policy that raises `TimeoutError` itself is a policy failure, not a missed deadline. Cancelling the task that awaits a decision cancels the decision: the `CancelledError` reaches the caller, and nothing falls back.

The fallback runs on the event loop, so it must be quick: the heuristic bot in production (BG-32), the random bot or a scripted policy in tests. If the fallback itself raises, the error propagates: that is a bug to see, not to hide.

## How the pool heals

A standard executor cannot stop one of its workers, and a task that missed its deadline keeps running. Two failures would therefore cost capacity for good:

- a worker that dies leaves the executor broken: it accepts no more work;
- a decision that missed its deadline after it started keeps its worker busy, perhaps forever if the policy is stuck in a loop.

In both cases the pool switches to a new executor at once, so the next decision goes to fresh workers, and it **stops** the old one: it kills the old executor's workers, then shuts it down. Decisions still running on the old executor fail with `BrokenProcessPool`, and their agents fall back. A decision that missed its deadline while it was still queued is cancelled, and nothing else is touched.

```mermaid
flowchart TB
    failure{"What failed?"}
    replace["Switch to a new executor, kill the old one's workers, shut it down"]
    drop["Cancel the queued decision"]
    keep["Keep the executor: the worker is fine"]
    fallback["The agent returns the fallback's decision"]
    failure -->|"a worker died"| replace
    failure -->|"a running decision missed its deadline"| replace
    failure -->|"a queued decision missed its deadline"| drop
    failure -->|"the policy raised or answered wrongly"| keep
    replace --> fallback
    drop --> fallback
    keep --> fallback
```

Killing the workers before shutting the executor down matters: the executor's manager thread then fails every pending decision with `BrokenProcessPool` and joins the dead workers, so stopping takes a few milliseconds, and a stuck policy can never hang shutdown. Shutting down with `cancel_futures=True` instead would cancel other agents' queued decisions, which those agents would take for their own cancellation. Python 3.13's executor offers no public way to reach its workers, so the pool reads its private process list, as Python 3.14's `terminate_workers()` does.

`max_tasks_per_child` would not help: it recycles a worker after a number of tasks, never a stuck one.

## Policies in workers

A worker unpickles a policy by importing its class from its module. Two rules follow, both part of the `Policy` contract:

- **Picklable**: a policy is an instance of a class defined at the top level of an importable module, holding picklable configuration. A class defined inside a function cannot be pickled, and the agent falls back.
- **Stateless**: a worker decides with a fresh copy of the policy, so any state the policy changed while deciding is lost, and which worker decides is not predictable. A policy's decisions may depend only on its configuration and the request.

## Wiring it

The server's composition root creates one pool, shares it among every `PolicyAgent`, and closes it at shutdown. The pool is a context manager, and `close()` stops every worker:

```python
pool = PolicyPool()  # one worker per available processor
random_bot = PolicyAgent(
    RandomPolicy(random.Random()),
    pool=pool,
    fallback=HeuristicPolicy(),  # BG-32
    deadline=5.0,
)
...
pool.close()  # at shutdown
```

Each agent has its own deadline. The production deadline and the pool's size are settings of the server (BG-22, BG-29, BG-63): `BG_BOT_DEADLINE` (5 s), `BG_BOT_BUDGET` (4 s, the budget of the TD 2-ply bot's search, which must be under the deadline) and `BG_POOL_WORKERS`, one worker per processor the server may use by default. The size is a choice, recorded here: a TD 2-ply decision holds a worker for up to its budget, so a pool of one worker per core leaves the other cores to the quick bots; a host with one core should set 2, so that a Random decision is never queued behind a 4 s search. A live arena of bots playing each other (BG-67) must run in a pool of its own, so that it never starves a guest's match.

**Worker initializer.** `PolicyPool(workers, initializer=...)` runs a function once in every worker as it starts, the first one and the workers of every replacement executor. The server's pool passes `warm_champion`, which loads the TD champion in the worker, so that the TD seats, which are `ChampionPolicy` values (three numbers, a few dozen bytes pickled), find the network in the worker's cache and read no file and unpickle no 130 KB array at any decision (BG-63). The first decision after a worker starts no longer pays for the load inside its deadline. An initializer must not raise: one that does breaks its executor, and `warm_champion` logs a champion that cannot be loaded and returns.

## How it is tested

The pool and agent tests use real spawned workers, and stay fast and deterministic:

- **Test policies that run in workers** (slow, crashing, failing, wrong answers) live in `backend/ai/tests/ai_test_policies.py`. The root `pyproject.toml` puts that folder on pytest's `pythonpath`, and spawned workers inherit the parent's `sys.path`, so they import the policies by name.
- **One pool per test module**, closed by its fixture, which also checks that no worker survives. Tests that watch worker processes build their own pools.
- **Timing never decides an outcome.** Success paths use a 60-second deadline, which costs nothing because a decision returns as soon as it is ready. Failure paths use deadlines of a fraction of a second against policies that would think for a minute, and the tests that need a worker to have started warm the pool first.
- **The event loop stays responsive.** While a policy sleeps for a second in a worker, a ticker coroutine on the event loop ticks at least ten times; run on the loop instead, the same policy stops the ticker.
- **Coverage.** Coverage does not follow spawned workers, so the workers run nothing that the in-process tests do not: their entry point is `policy_decision`, a public function the unit tests cover. The package reaches 100% branch coverage in the parent process.
- **No flakiness under load.** In stress runs, three and then six copies of the AI suite ran at once on one busy machine, and every run passed.

The scenarios include a whole 1-point match between two `PolicyAgent`s through the pool, in which every decision equals the one the policy makes in-process. Others cover a crash beside a running decision (both fall back, and the executor is replaced once), a stuck worker (it no longer runs once the pool has answered), a queued decision that misses its deadline (the decisions ahead of it are answered normally), closing a pool with a decision in flight, and a cancelled caller.
