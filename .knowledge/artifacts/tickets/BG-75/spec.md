# Spec: Server performance targets from a benchmark (PRD OQ-04)

**File:** `.knowledge/artifacts/tickets/BG-75/spec.md`
**Task ID:** BG-75
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `test/BG-75-server-performance`, uncommitted, on `main` at
06de32c; measured on the owner's machine with PostgreSQL 16 on the host, since Docker is off)

---

## Overview

- **Summary.** Answer PRD OQ-04: what numbers does the server promise? `make bench-server`
  starts the real server over loopback, plays many matches at once against it (each a guest
  against the Random bot, with seeded dice and a fixed command mix) and reports the commands'
  round trip, the throughput and the memory, on the in-memory store and on PostgreSQL. It also
  measures a reconnect that catches up 200 events and every rung of the bot ladder against its
  deadline through the process pool. The targets are written from those measurements, with a
  stated margin, in `.knowledge/05-operations/07-performance.md`, and `make bench-server-check`
  holds a short run to them.
- **Problem.** The PRD left the targets open ("no numeric throughput target yet", AS-02) until
  a benchmark existed. BG-9 and BG-48 measure the engine and the search; nothing measures the
  server, whose single event loop is the one resource every match shares.
- **Goals.** One command that measures the server as a client sees it; numbers with the
  machine and its load beside them; targets with a margin; a regression check that runs locally
  and prints a verdict; OQ-04 closed with a pointer.

## Success Criteria

- **S001-BENCH**: `make bench-server` starts the server as a process of its own over loopback,
  plays N concurrent matches, each a guest against the Random bot with seeded dice and a fixed
  command mix, and reports the commands' round trip (p50, p95, p99), the throughput, and the
  server's resident memory (the process, its pools' workers, and the share of a match), on the
  in-memory store and, with a database URL, on PostgreSQL. It is never part of `make check`.
- **S002-CATCH-UP**: a reconnect that catches up 200 events (the bound of ADR-005) is timed,
  idle and with other matches in play, beside a reconnect that misses nothing and one that
  gets a snapshot.
- **S003-LADDER**: the decision time of every rung of BG-63's ladder over BG-56's five fixed
  positions, through a real process pool, is printed against its deadline, with the fallbacks
  and the decisions that took longer than the deadline, at one decision at a time, as many as
  the pool has workers, and more (a queue).
- **S004-PAGE**: the performance page has the numbers with the machine and its load, the
  targets with their margins, and the movegen and search figures beside them.
- **S005-TARGETS**: `backend/server/benchmarks/targets.json` records each target with its
  limit, its direction, the figure it was set from and how; the page and the file agree.
- **S006-CHECK**: `make bench-server-check` makes a shorter run at the recorded load,
  compares it with the targets within a tolerance, prints a verdict per target and exits 1 if
  one fails. No workflow runs it; `.github/` is untouched.
- **S007-OQ04**: PRD OQ-04 is closed with the numbers and a pointer to the page; AS-02 points
  to it.
- **S008-PROFILE**: where a measurement missed what the product needs, the cause was found by
  profiling first (PY601); a small fix is in this ticket, anything larger is recorded with a
  follow-up.
- **S009-VALIDATED**: `nice -n 10 make check`, `make docs`, `pre-commit` on the changed files
  and `make bench-server-check` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-SERVER-PROCESS**: `bench_serve.py` serves the composition root's application
  (`build_application` over `database_for`, seeded dice, `create_app`, uvicorn) and stops when
  its standard input closes; `bench_process.serving` starts it, waits for `/api/v1/health` and
  stops it (Q001, Q002, Q003).
- **F002-GUEST**: `bench_guest.py`: a guest that speaks the browser's protocol with the
  protocol package's own models, plays a match with a fixed command mix and times each
  command's round trip and each play's reply (Q004, Q011).
- **F003-MATCHES**: `bench_runs.run_matches`: N matches opened and held idle at a gate, the
  memory read, the gate released, the matches played, the memory read again, the server's own
  counters scraped (Q005).
- **F004-CATCH-UP**: `bench_runs.run_catch_up`: a long match left at rest after its 200th event,
  probed by new sockets that say `hello` with 200, 0 and all events missed (Q008).
- **F005-LADDER**: `bench_ladder`: the catalogue's own seats over a real pool, BG-56's five
  positions, the fallback seen through `watching_fallbacks` (Q009).
- **F006-REPORT**: `bench_report`: tables like `make bench-search`'s, with the machine and its
  load in the header, and a JSON file of the whole run (`--json`).
- **F007-TARGETS**: `bench_targets`: the record, the figures a run gives, the verdict with a
  tolerance, the parts a check needs (Q007, Q012).
- **F008-CLI**: `server_benchmark.py run` and `check`; `make bench-server` and
  `make bench-server-check`.
- **F009-DOCS**: the performance page and its index entry, OQ-04 and AS-02 in the PRD,
  `AGENTS.md`, the server's README, the architecture's quality table.

**Non-Functional Requirements**

- **N001-NO-DEPENDENCY**: the standard library and what the workspace has (the server's
  `websockets` and `prometheus-client`, the protocol package, the dev group's `httpx2`); no
  package is added (Q005).
- **N002-NO-KILL**: no process is killed: the server ends when its input closes, a hung one is
  asked to terminate, and every server a run starts is stopped by the run (Q001).
- **N003-NO-PAID-MODEL**: the application is built without a Claude client, so no paid model
  is ever seated or called.
- **N004-ISOLATED**: the benchmark uses its own port (8175 by default) and, for PostgreSQL, a
  database made for it; it never touches the default ports or the development database.
- **N005-TYPED**: mypy `--strict` and ruff pass over `backend/server/benchmarks/` (the
  Makefile's typecheck already includes a package's `benchmarks` folder).

**Edge Cases**

- **E001-NO-DATABASE**: without a database URL the PostgreSQL rows are not made and the
  targets that name PostgreSQL are skipped by the check, never failed.
- **E002-NOTHING-MEASURED**: a check that measured no figure does not pass.
- **E003-SHORT-MATCH**: a match that ends before its 201st event cannot rest for the catch-up;
  the benchmark plays up to five long matches and says so if none lasts.
- **E004-REFUSED-COMMAND**: a command the server refuses stops the run with the server's code
  and message: a run with a failure has no numbers worth printing.
- **E005-STUCK-MATCH**: a match silent for two minutes stops the run.

**Out of Scope**

- Scaling claims: the targets are one instance, one worker, one machine class (ADR-005).
- A workflow that runs the benchmark: adding it to the nightly run changes `e2e.yml`, which
  needs the owner's approval; the check stays local.
- Browser rendering performance (BG-77) and the frontend's own budgets.
- Load on the Bot API or the arena's exhibitions; the paid models.

## Technical Approach

The benchmark is a client of the server, as a browser is: it reaches it only over the network.
Its modules sit in `backend/server/benchmarks/`, next to the server's other scripts, and the
root `pyproject.toml` adds the folder to pytest's `pythonpath`, mypy's `mypy_path` and ruff's
`src`, so that the tests import them (Q010).

```mermaid
flowchart LR
    CLI["server_benchmark.py<br/>run / check"] --> Runs["bench_runs<br/>matches, catch-up"]
    CLI --> Ladder["bench_ladder<br/>pool + catalogue seats"]
    Runs --> Proc["bench_process<br/>start, stop, ps"]
    Proc -->|stdin closes to stop| Serve["bench_serve.py<br/>the real app, seeded dice"]
    Runs --> Guest["bench_guest<br/>protocol client"]
    Guest -->|REST + WebSocket, loopback| Serve
    CLI --> Report["bench_report<br/>tables, JSON"]
    CLI --> Targets["bench_targets<br/>targets.json, verdict"]
```

### What is measured, and how

| Figure | Where it is read |
|---|---|
| Command round trip | the client's clock, from sending a command's frame to the `ack` with its `cmd_id`; the events come before the `ack` |
| Reply | a play sent to the guest's next decision: the bot's turn in the pool included |
| Throughput | acknowledged commands over the time between the gate's release and the last match's end |
| Memory | `ps` resident set of the server process, and of every process below it (the pools' workers), read at the baseline, with all matches open, at the peak (every quarter second) and at the end |
| CPU | `ps` CPU time of the server process over the same window; the client's own, from `time.process_time` |
| Catch-up | `hello` sent to `presence` received, counting frames and bytes without parsing them |
| Decision time | `PolicyAgent.decide` through a real pool, with the fallback seen by `watching_fallbacks` |

## Detailed Component Design

| Module | Role |
|---|---|
| `bench_stats.py` | `percentile`, `Summary`, `summarise` |
| `bench_errors.py` | `BenchmarkError` |
| `bench_process.py` | `serving`, `BenchServer`, `Footprint`, `parse_process_table`, `footprint_of`, `parse_cpu_time` |
| `bench_serve.py` | the server process |
| `bench_guest.py` | `Site`, `Guest`, `CommandMix`, `Samples`, `Gate`, `play_match`, `choose`, `new_command_id` |
| `bench_runs.py` | `Store`, `MatchesRun`, `CatchUpRun`, `Counters`, `run_matches`, `run_catch_up` |
| `bench_ladder.py` | `POSITIONS`, `RungResult`, `measure_ladder`, `measure_rung`, `warm_pool` |
| `bench_report.py` | `Machine`, `table`, the `format_*` functions, `as_json` |
| `bench_targets.py` | `Target`, `Targets`, `Verdict`, `load_targets`, `figures_of`, `judge`, `passed`, `parts_of` |
| `server_benchmark.py` | the command line |
| `targets.json` | the recorded targets |

## Testing Strategy

- **U001-STATS**: percentiles by interpolation on fixtures and by property (ordered, within the
  values); a summary's figures and its refusals.
- **U002-PROCESS**: the process table, the footprint of a tree (descendants only), the CPU time
  formats of macOS and Linux.
- **U003-GUEST**: a command id is a version-7 UUID the protocol accepts; the mix (every eighth
  turn a double where the cube may turn, every tenth command repeated); `choose` answers every
  kind of decision from the protocol's golden fixtures.
- **U004-TARGETS**: the verdict of a figure against a ceiling and a floor, with and without a
  tolerance; skipped targets; a run that measured nothing; the figures a run gives at the
  targets' load; the committed record parses and every limit has its margin.
- **U005-REPORT**: the tables' layout and figures, and the JSON.
- **U006-LADDER**: the five positions; the cheap rungs through a real one-worker pool with no
  fallback; a deadline of 1 ms makes every decision a counted fallback.
- **I001-RUN**: `server_benchmark run` of one one-point match, with its catch-up, exits 0 and
  prints its tables; the JSON has 200 frames for the 200-event catch-up, 1 for the snapshot.
- **I002-CHECK**: `check` against a record exits 0 on a limit it meets and 1, printing `FAIL`,
  on one it cannot; a missing record exits 2.

## Risk Assessment

- **R001-NOISE**: a time-bounded benchmark on a shared machine is noisy. Mitigation: the header
  prints the load average, the targets come from the median of three runs and carry a margin
  of two to three times, and the check has a tolerance on top.
- **R002-CLIENT-BOUND**: a Python client could be the bottleneck and measure itself. Mitigation:
  the table prints the client's CPU share, which stayed at a quarter of a core (Q011).
- **R003-HOST-DIFFERS**: PostgreSQL 16 on the host is not the pinned 17 container, and macOS
  is not the Linux container. Mitigation: the page says so; the check's tolerance and margins
  are wide; the figures are a promise about one machine class, not a transferable result.

## Open Questions

### Q001-SERVER-AS-A-PROCESS

**Decision:** the server runs as a child process (`bench_serve.py`), not in the benchmark's
own loop. The memory of a server is the question, and a process that also holds a client and
its measurements would blur it; a separate process also gives the server its own event loop and
core, as in production. The script stops when its standard input closes, so a benchmark that
dies takes its server with it, and nothing is killed: `Popen.terminate` is the fallback for a
server that does not stop, and an error names it.

### Q002-SEEDED-DICE-WITHOUT-A-PRODUCTION-SETTING

**Decision:** the script builds the application itself, `build_application(database=...,
dice=SeededDiceSource(seed), settings=...)`, as BG-76's recording does, and hands it to
`create_app(environ, application=...)`; no setting makes production's dice predictable. With no
`BG_DATABASE_URL` the script keeps the data in memory, which only a script that builds its own
application can do (production refuses). The Random bot's own generator is unseeded (the
catalogue builds it), so a seed names the rolls, not the bot's plays, and the matches' lengths
vary a little.

### Q003-PRODUCTION-SETTINGS

**Decision:** `BG_ENV=production`, the metrics on with a token, JSON logs at `INFO` to a file:
the cost of the logs and the metrics is the server's cost, and the metrics give the benchmark
the bot's decisions and fallbacks from the server itself. Only the guest-creation limit is
raised (`BG_GUEST_SESSIONS_PER_HOUR`), since every match has a guest of its own.

### Q004-CLOSED-LOOP-CLIENTS

**Decision:** each guest plays as fast as the server answers (a closed loop, `--think 0`), so
N concurrent matches are N guests that never pause: the server's one core saturates and the
round trip grows with N. That is the stress figure the targets are set on, a ceiling no
crowd of people reaches; `--think` paces the guests as people are paced, and the page records
one paced run. The server's CPU share, read from `ps`, says when the core is the limit.

### Q005-MEMORY-FROM-PS

**Decision:** resident memory is read from `ps -A -o pid=,ppid=,rss=`, the same command on macOS
and Linux, so no package (psutil) is added. A match's memory is the server process's growth
over its baseline, read after a first match has started the pool's workers and loaded the
champion, divided by the matches: at the peak while they play (the figure the target uses) and
once they are over. The pools' workers are counted apart and in the whole.

### Q006-TWO-POOL-WORKERS

**Decision:** the benchmark runs the server with `BG_POOL_WORKERS=2`, the figure the
settings page gives for a one-core host, not the machine's processor count: the default
(one per processor, 14 here) would make the whole server's memory depend on the machine. The
page gives the memory of one worker, so the whole server is a sum.

### Q007-TARGETS-IN-A-FILE

**Decision:** the targets live in `targets.json` beside the benchmark, with the figure each was
set from and how, so the check and the page read one record; the figures are per store, and a
PostgreSQL target is skipped when there is no database. A drift test of the page against the
file was not written: the page is prose around the numbers, and the test of the file checks
that every limit is on the right side of its measurement.

### Q008-CATCH-UP-BY-COUNTING

**Decision:** the probe counts the frames between `hello` and `presence` and their bytes
without parsing them: parsing is the client's work, and a browser's cost is not the server's.
The match that is reconnected to is a 7-point match left at rest at its first decision from
`seq` 201, so that its log holds more than the 200 events a reconnect replays; the probes miss
200 (the replay's worst case), none, and all (a snapshot).

### Q009-LADDER-THROUGH-THE-CATALOGUE

**Decision:** the rungs are the catalogue's own entries (`ladder_entries()`), their seats built
with the server's tuning, over a real `PolicyPool` whose workers load the champion as the
server's do; each worker is started and warmed before anything is timed, as the first decision
of a real server pays that once. BG-56's five positions are built from the engine as its pool
test builds them (they live in a test module the benchmark cannot import). Concurrency 1
measures the bot, as many as workers the busiest pool without a queue, and more shows the queue
costing the deadline.

### Q010-WHERE-THE-CODE-LIVES

**Decision:** `backend/server/benchmarks/` (the ticket's path), modules named `bench_*` so that
no name clashes on pytest's path, the folder added to `pythonpath`, `mypy_path` and ruff's
`src` in the root `pyproject.toml`. The Makefile's `typecheck-backend` already checks a
package's `benchmarks` folder. The folder's modules are imported by the test run's doctests
too, so none does anything on import; `bench_serve.py` imports the server inside `main`, so
that the pool's spawned workers, which import it as their main module, do not pay for the
server's imports in memory, which a real server's workers do not.

### Q011-TYPED-CLIENT

**Decision:** the guest parses what the server sends with `parse_server_message` and builds its
frames with the protocol's models: the benchmark checks the wire contract as it measures, and
needs no untyped dictionary. Its cost, a quarter of one core at the saturation of the server,
is printed in every row (`cli cpu`) so that a reader can see the client was not the limit. The
catch-up probe is the exception (Q008).

### Q012-MARGINS

**Decision:** each limit is the median, over three runs, of the figure at the targets' load,
times a margin that fits the figure: 2.8 to 3 times for a time in memory, where noise
dominates; 1.5 to 2.5 times for a time on PostgreSQL, where the stress figure is already
near the 100 ms a person notices and a larger margin would promise nothing; about half for a
throughput; 2.3 times for the memory of a match, which holds the first traffic's one-off
growth; 1.5 times for the whole server's size; one in a hundred for the share of decisions
the bot made itself. The check adds a tolerance of 25% on top of the limit, which a target
may override (the share of decisions without the fallback has none: 25% of 0.99 would pass
three decisions in four). The values and their basis are in `targets.json` and on the
performance page.
