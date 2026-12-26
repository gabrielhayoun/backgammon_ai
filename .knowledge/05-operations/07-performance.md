# Performance

What the server promises, and the measurements behind each promise (PRD OQ-04, BG-75). `make bench-server` starts the real server over loopback, plays guests against it with the protocol a browser speaks, and reads what the commands, the reconnects, the bots and the memory cost. This page gives the targets, the numbers they were set from with the machine and its load, how to read them, and the move-generation and search figures that sit under them.

The targets are a promise about **one instance, one uvicorn worker and one machine class** (ADR-005). They are not a scalability claim: the server is one event loop on one core, and the numbers say how far that core goes.

## The targets

Recorded in `backend/server/benchmarks/targets.json`, which `make bench-server-check` reads. Each limit is the median of three runs times a margin, and the check adds a tolerance of 25% on top (none on the share of decisions the bot made itself), since a short run is noisier than the three that set the limits. Matches are three points, a guest against the Random bot; "never pause" means a guest that answers as fast as the server lets it, which keeps the server's core full: a stress no crowd of people reaches (the paced run below is what people do).

| Target | In-memory store | PostgreSQL | Measured (median of three) | Margin |
|---|---|---|---|---|
| Command round trip, p95, at 25 matches that never pause | at most 60 ms | at most 120 ms | 21.4 ms; 77.9 ms | 2.8 and 1.5 times |
| Throughput, at the same load | at least 500 commands/s | at least 120 commands/s | 967; 228 | about half |
| Catch-up of 200 events (`hello` to `presence`), p95, with 25 other matches that never pause | at most 70 ms | at most 400 ms | 22.9 ms; 160 ms (idle: 19 and 21 ms) | 3 and 2.5 times |
| Decisions the bot made itself, over the five positions of BG-56, one at a time and as many as the pool has workers | at least 99% | | 100% (1,050 of 1,050) | one in a hundred |
| Slowest decision of any rung over its deadline (5 s) | at most 40% | | 17.6% (TD 2-ply) | 2.3 times |
| Memory a match costs the server process (growth at the peak, at 25 matches) | at most 0.75 MiB | at most 0.75 MiB | 0.32; 0.36 MiB | 2.3 and 2.1 times |
| The whole server's resident memory, with two pool workers, at 25 matches | at most 330 MiB | at most 330 MiB | 217.5; 219.2 MiB | 1.5 times |

What a person needs, which the limits keep under: a command that takes less than about 100 ms feels instant, so the round trip's p95 stays under it in memory with room to spare and near it on PostgreSQL only under the stress. At the pace of people (100 matches, a command every second or so) the p95 is **9 ms in memory and 15 ms on PostgreSQL**. A decision never misses its deadline unless more decisions queue in the pool than it can run: with two workers, up to a dozen TD 2-ply decisions at once still fit in the 5 s (see "The ladder").

Settings of the measured server: production (`BG_ENV=production`, JSON logs at `INFO`, the metrics on with a token), `BG_POOL_WORKERS=2`, the arena's pool unused, one uvicorn worker, seeded dice. The paid models are never seated.

## How it was measured

```bash
make bench-server                    # the in-memory store; add BG_BENCH_DATABASE_URL for PostgreSQL
make bench-server-check              # a short run against targets.json, with a verdict
make bench-server ARGS="--matches 100 --length 1 --think 1.0 --parts matches"   # at the pace of people
make bench-server ARGS="--parts ladder --ladder-bots bot-td-2ply --ladder-concurrency 1,8,16"
```

- **The server** runs as a process of its own (`bench_serve.py`): the composition root's application with seeded dice, served by uvicorn on port 8175. The benchmark ends it by closing its input; nothing is killed. The Random bot's own generator is not seeded, so a seed names the rolls and not the bot's plays, and matches differ in length.
- **The guests** (`bench_guest.py`) make a guest, start a match, open the match's WebSocket with the cookie and the page's `Origin`, say `hello`, and answer every `decision_required` from a fixed mix: `roll`, with an `offer_double` on every eighth turn where the cube may turn; `submit_play` with a leaf of the graph that rotates with the command count; every tenth command sent again, which the server answers as a duplicate. A command runs at a time, as the protocol has a connection do.
- **The round trip** is the client's clock from sending a command to its `ack`; the events come before the `ack`. The **turn** is a play sent to the guest's next decision, so it includes the bot's whole turn in the pool.
- **Memory** is the resident set that `ps` reports, for the server process and every process below it (the pool's workers). A match's share is the server process's growth over its baseline, read after a first match has started the workers, with all matches open and idle (**open**), at the largest value seen while they play (**play**), and after they end (**kept**).
- **The catch-up** is a long match left at rest after its 200th event; new sockets of the same guest say `hello` having missed 200 events (the bound of ADR-005: the server replays each), none, or all (one `snapshot`). It counts the frames between `hello` and `presence` and does not parse them: parsing is the client's.
- **The ladder** builds the catalogue's own seats over a real process pool whose workers load the champion as the server's do, warms every worker, and asks each rung for its decision on BG-56's five fixed positions (three openings, a middle game and the heaviest position), counting the fallbacks the agent reports.

## The numbers

Recorded on 2026-12-26 on an Apple M4 Max (14 processors, 36 GiB) with macOS 27.2.1, CPython 3.13.15, the server and the client on the same machine over loopback. **The load average, printed at the start of each run, was 2.8 (run 1), 2.3 (run 2), 5.6 (run 3, which followed run 2 directly), 3.9 (the paced run) and 4.4 (the ladder's queue)**: the machine was otherwise idle apart from the owner's usual sessions, and the higher values are mostly the benchmark's own previous run. PostgreSQL is **version 16 on the host** (`127.0.0.1:55499`, trust authentication, a database made for the run), not the pinned 17 container: Docker is off, so `make db-up` was not used.

### Commands, at matches that never pause

First run, three-point matches; the 100-match rows come from a separate run of one-point matches. `srv` and `cli` are the share of one processor that the server process and the benchmark's own client used.

| Store | Matches | Commands | cmd/s | p50 ms | p95 ms | p99 ms | max ms | srv | cli |
|---|---|---|---|---|---|---|---|---|---|
| memory | 1 | 80 | 741 | 0.56 | 1.75 | 2.73 | 5.4 | 83% | 20% |
| memory | 10 | 2,698 | 1,028 | 3.63 | 7.40 | 12.85 | 25.0 | 104% | 23% |
| memory | 25 | 3,842 | 1,136 | 10.49 | 18.77 | 28.37 | 44.5 | 105% | 24% |
| memory | 50 | 7,537 | 1,116 | 20.88 | 35.99 | 45.69 | 51.4 | 105% | 25% |
| memory | 100 | 11,240 | 1,011 | 52.43 | 86.79 | 109 | 130 | 105% | 26% |
| PostgreSQL | 1 | 104 | 158 | 2.84 | 6.05 | 12.21 | 27.6 | 76% | 6% |
| PostgreSQL | 10 | 1,634 | 239 | 18.17 | 27.25 | 34.26 | 46.7 | 101% | 8% |
| PostgreSQL | 25 | 5,308 | 238 | 44.69 | 76.18 | 96.81 | 185 | 101% | 8% |
| PostgreSQL | 50 | 7,609 | 234 | 75.27 | 185 | 263 | 486 | 101% | 8% |
| PostgreSQL | 100 | 10,425 | 231 | 209 | 417 | 608 | 1,011 | 101% | 8% |

- **The server's core is the limit.** From ten matches on, the server process uses a whole core (`srv` 101 to 105%) and the throughput stops growing: about 1,000 to 1,100 commands a second in memory, 230 to 240 on PostgreSQL. The round trip then grows with the number of guests waiting, as a queue does (p50 is about the matches times the cost of one command). The benchmark's own client stays at a quarter of a core in memory and a twelfth on PostgreSQL, so it is not what is measured.
- **A guest's command is more than one command.** A guest's `submit_play` makes the Random bot roll and play, so the server applies 1.9 commands for each one a guest sends (its own `backgammon_commands_total` says so, in both stores and at every load): the throughput above counts the guest's, and the server's own is about twice it.
- **By type**, at 25 matches in memory: `roll` 11.0 ms p50 and 18.8 p95; `submit_play` 10.2 and 18.4; `offer_double` 11.4 and 13.1; a repeated command 9.8 and 19.5. The type changes nothing: the queue does.
- Three runs at 25 matches gave p95 of 18.8, 22.4 and 21.4 ms in memory and 76.2, 81.7 and 77.9 on PostgreSQL; throughputs of 1,136, 967 and 944, and 238, 223 and 228 commands a second. The medians are the targets' "measured".

### At the pace of people

100 guests, one-point matches, each waiting between half a second and a second and a half before every command (seeded, so the guests do not stay in step): about 100 commands a second while the matches last, falling as they end (the slowest took six minutes).

| Store | Commands | p50 ms | p95 ms | p99 ms | max ms | Turn p95 ms | srv |
|---|---|---|---|---|---|---|---|
| memory | 10,818 | 2.48 | 9.35 | 17.76 | 70.0 | 16.8 | 10% |
| PostgreSQL | 10,322 | 4.74 | 14.50 | 23.24 | 39.1 | 31.7 | 22% |

A first attempt without the jitter had the hundred guests release their commands in the same instant, once a second: p95 was 29.8 ms in memory and 72.2 ms on PostgreSQL for the same average load. People are not in step, so the jittered run is the one that stands for them.

### Memory

The server process after its first match (`base`), with every match open and idle, at its peak while they play, and the growth per match (`open/m`, `play/m`). Three-point matches, except the 100.

| Store | Matches | base MiB | open | peak | open/m | play/m | workers | whole |
|---|---|---|---|---|---|---|---|---|
| memory | 10 | 103.0 | 104.4 | 110.5 | 0.145 | 0.759 | 104.6 | 215.2 |
| memory | 25 | 103.3 | 106.9 | 113.6 | 0.144 | 0.414 | 105.1 | 218.7 |
| memory | 50 | 103.4 | 110.5 | 118.5 | 0.142 | 0.302 | 105.2 | 223.8 |
| memory | 100 | 102.9 | 118.2 | 125.1 | 0.153 | 0.222 | 105.2 | 230.2 |
| PostgreSQL | 10 | 105.5 | 107.2 | 112.3 | 0.164 | 0.675 | 105.1 | 217.3 |
| PostgreSQL | 25 | 105.3 | 109.6 | 114.2 | 0.175 | 0.358 | 105.3 | 219.5 |
| PostgreSQL | 50 | 106.7 | 114.7 | 119.2 | 0.160 | 0.250 | 104.8 | 224.0 |
| PostgreSQL | 100 | 104.4 | 122.5 | 127.5 | 0.181 | 0.231 | 105.4 | 232.9 |

- **An open match costs about 0.15 MiB** (its session, its socket and its queues), the same in both stores. On top of the idle server there is a one-off growth of about 6 to 8 MiB when traffic starts, which the figure `play/m` spreads over the matches: that is why it falls from 0.76 at ten matches to 0.22 at a hundred. The target uses 25 matches, so it contains that spread; the true marginal cost is the 0.15 MiB.
- **The in-memory store keeps a finished match** (its events, about 220 for a one-point match), and Python does not give the memory back, so `kept/m` equals `play/m` there; PostgreSQL keeps it outside the process (`kept/m` 0.24 against `play/m` 0.25 at 50 matches: the sessions and buffers, not the log).
- **The server is about 105 MiB idle, and each pool worker 52.6 MiB** (the interpreter, numpy and the champion network). The whole server is the sum: with two workers, 215 to 233 MiB from ten to a hundred matches. The default pool has a worker for each processor (14 here), started as decisions need them, so a server at its default size on this machine can reach 105 MiB plus 14 times 52.6, about 840 MiB; the arena's own pool (`BG_ARENA_WORKERS`, 2 by default, started on first use) adds two more. Size `BG_POOL_WORKERS` to the memory, not to the processors.
- The resident set counts the pages the processes share, so the whole is an upper bound of what a container's memory limit counts.

### Reconnect: catching up 200 events

A guest's match at rest after its 200th event, probed 30 times for each kind; the server idle (`load` 0) and with 25 other matches that never pause (first run). `catch` is `hello` sent to `presence` received; `ready` is starting to connect to the guest's decision received (the board is playable again).

| Store | Load | Reconnect | Frames | KiB | catch p50 ms | catch p95 ms | catch max ms | ready p95 ms |
|---|---|---|---|---|---|---|---|---|
| memory | 0 | 200 events | 200 | 116.5 | 12.77 | 19.27 | 40.85 | 22.31 |
| memory | 0 | snapshot | 1 | 0.7 | 1.74 | 1.94 | 2.26 | 11.68 |
| memory | 25 | 200 events | 200 | 115.4 | 18.48 | 22.59 | 24.72 | 45.36 |
| memory | 25 | snapshot | 1 | 0.7 | 9.59 | 12.26 | 13.34 | 37.02 |
| PostgreSQL | 0 | 200 events | 200 | 115.5 | 15.84 | 21.08 | 30.76 | 22.49 |
| PostgreSQL | 0 | snapshot | 1 | 0.7 | 8.77 | 10.74 | 10.79 | 14.34 |
| PostgreSQL | 25 | 200 events | 200 | 116.7 | 119 | 144 | 166 | 152 |
| PostgreSQL | 25 | snapshot | 1 | 0.7 | 105 | 139 | 210 | 147 |

- **The worst case of ADR-005's bound is cheap**: 200 `event` frames, 116 KiB, a median of 13 ms idle in memory and 16 ms on PostgreSQL; a snapshot is one frame of 0.7 KiB and a few milliseconds. With 25 guests that never pause the in-memory server still answers in 23 ms (p95); PostgreSQL's 144 ms is a queue behind a full core, not the catch-up's cost: the snapshot takes as long there.
- The socket's opening is 1 to 3 ms idle and 6 to 19 ms behind the busy server.

### The ladder through the process pool

Every rung of the ladder (the catalogue's seats, the 5 s deadline, the TD 2-ply search's 4 s budget) on BG-56's five positions, five times each, through a two-worker pool, first run. Times in milliseconds, p50 and slowest; **no decision of any rung fell back, and none was late, at one, two or eight decisions in the pool**.

| Bot | One at a time | Two at once (the workers) | Eight at once | Slowest over the deadline (at most two at once) |
|---|---|---|---|---|
| `bot-random` | 0.25 / 0.70 | 0.33 / 0.72 | 1.00 / 1.48 | 0.0% |
| `bot-heuristic` | 0.31 / 0.46 | 0.38 / 0.58 | 1.00 / 1.61 | 0.0% |
| `bot-pubeval` | 0.27 / 0.35 | 0.34 / 0.48 | 1.01 / 1.50 | 0.0% |
| `bot-heuristic-1ply` | 31.3 / 40.1 | 32.3 / 44.1 | 128 / 138 | 0.9% |
| `bot-td-0ply` | 0.32 / 0.47 | 0.37 / 0.50 | 0.99 / 1.48 | 0.0% |
| `bot-td-1ply` | 13.9 / 21.0 | 14.3 / 18.4 | 51.8 / 60.6 | 0.4% |
| `bot-td-2ply` | 621 / 757 | 643 / 791 | 2,655 / 2,741 | 15.8% |

The slowest TD 2-ply decision of the three runs was 1.16 s, 23% of the deadline. The cheap rungs cost the pool's round trip, 0.3 ms.

**Where the deadline gives way** is a queue, not the bot. A TD 2-ply decision keeps a worker for about 0.65 s, so a worker decides 1.5 of them a second. With two workers and *n* decisions asked at the same instant (a later run, TD 2-ply only, the load average 4.4):

| Decisions at once | p50 ms | p95 ms | Slowest, share of the deadline | Fell back | Later than the deadline |
|---|---|---|---|---|---|
| 8 | 2,715 | 2,807 | 56% | 0 | 0 |
| 12 | 3,982 | 4,161 | 83% | 0 | 0 |
| 16 | 3,112 | 4,985 | 100% | 11 of 25 | 2 |
| 24 | 4,562 | 5,004 | 100% | 13 of 25 | 12 |

So the pool holds about six TD 2-ply decisions for each worker before the later ones fall back to the heuristic bot, which is the design working (the match goes on, FR-303); TD 1-ply holds 24 at once with a slowest of 169 ms. These are decisions asked at the same instant: matches rarely think together, since a person moves between them.

### The check

`make bench-server-check` on the same machine, the load average 3.7, with PostgreSQL, about two and a half minutes (25 matches that never pause on each store, a catch-up probed ten times with 25 other matches in play, and one pass of the ladder with two decisions at once): every target passed, at 18.3 ms and 76.1 ms for the round trip's p95, 1,071 and 238 commands a second, 23.5 and 139 ms for the catch-up, 100% of the decisions the bot's own, the slowest at 16% of its deadline, 0.33 and 0.40 MiB a match and 218 and 220 MiB for the whole server. Without a database URL the PostgreSQL targets are skipped, not failed, and the run takes about a minute.

## What the numbers say

- **Capacity** is one core: about 1,000 guest commands a second in memory and 230 on PostgreSQL, each command also making the bot play. At the pace of people, a command a second in each of 100 matches, the server used 10% (memory) or 22% (PostgreSQL) of its core, averaged over a run with a long tail, and the p95 stayed at 9 and 15 ms. Do not quote either as a scalability claim: nothing past 100 matches was tried, sockets and file descriptors were not pushed, and the machine is a laptop.
- **PostgreSQL costs 4.2 ms of the server's CPU a guest command, the in-memory store 0.9**: the server process is at 101% of its core in both, so the extra time is spent in the server, in the database adapter, and not waiting for PostgreSQL. See the profile.
- **Memory is small and flat**: about 105 MiB, 0.15 MiB a match and 52.6 MiB a worker. Two workers and a hundred matches are 233 MiB.
- **The decisions fit their deadlines** with a margin of 4 to 6 times for the slowest rung, and fall back only when more than about a dozen TD 2-ply decisions queue on two workers.

## Where the time goes

Profiled (PY601) under 25 matches that never pause, with `cProfile` on the server process (a scratch script, not committed; the profiler makes everything two to three times slower, so read the shares, not the times):

- **In memory the profile is flat.** Of the busy time, about a fifth builds the wire view of a decision and of each event (`mappers.py`, the legal-move graph and the match view, validated by Pydantic), about a sixth is the engine's move generator and decider, an eighth is the JSON logs (four lines a command), a seventh is the socket send (the JSON dump and the permessage-deflate compression) and the rest is spread over the queues and the metrics. No function's own time is above 4% and no part above a fifth, so there is no cheap fix: a rewrite of one part would move the total by a few percent.
- **On PostgreSQL the adapter is the cost.** The run's 4,731 guest commands (about 9,100 applied, the bot's included) sent about 80,000 statements, 17 for each guest command, each a round trip through SQLAlchemy's statement building and cache keys, psycopg's execution and the greenlet that bridges them, with a commit for each unit of work. The server's core is full at 230 commands a second, so the time is in the server. That is not a miss against what the product needs (p95 is 15 ms at the pace of people, 78 ms at the stress), so it is recorded and not fixed here (follow-up below).

## The engine and the search beside them

The server's numbers sit on these, which have their own benchmarks (`make bench`, `make bench-search`) and pages.

| Figure | Value | Source |
|---|---|---|
| Move generation, the fast generator | 32.2 µs a position, 31,045 positions a second, 601,446 plays a second; 12.2 times the reference | `make bench`, 2026-12-23, the page on fast move generation |
| The legal-move graph of a roll | 137.3 µs a position and roll, 7,283 a second | the same |
| TD 0-ply, in the process | 0.0 ms median, 0.3 ms p99, 16,734 decisions a second | `make bench-search ARGS="--games 60 --every 50"`, 2026-12-25, the n-ply search page |
| TD 1-ply, in the process | 8.2 ms median, 36.8 ms p99, 59.1 ms slowest | the same |
| TD 2-ply, top 4, in the process | 652 ms median, 1.9 s slowest | the same (a quieter run: 0.38 s median) |
| TD 1-ply and 2-ply through the pool, five positions | 13.9 ms and 621 ms median | this page |

The pool adds about 0.3 ms a decision and the five positions are heavier than the average decision, which is why the pool's TD 1-ply median is above the benchmark's.

## Follow-ups

- **The PostgreSQL write path.** Each guest command costs about 17 statements and 4.2 ms of the server's core, against 0.9 ms in memory. Folding the reads of a unit of work (the version, the existence of the command id, the events since a `seq`) into fewer statements, and building the statements once, would lift the 230 commands a second. Nothing requires it today.
- **A run in the Linux container.** These are a Mac's loopback and PostgreSQL 16 on the host. Run `make db-up`, `make db-migrate` and `BG_BENCH_DATABASE_URL=... make bench-server` where Docker is on, and again in the production image (BG-80 checks the numbers against a host's CPU and memory limits); the targets carry margins for the difference, and the check tolerates 25% more.
- **The nightly run.** Adding `make bench-server-check` to `e2e.yml`'s nightly run changes CI, which awaits the owner's approval; until then it runs by hand.
