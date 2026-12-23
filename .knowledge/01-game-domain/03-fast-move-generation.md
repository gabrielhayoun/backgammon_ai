# Fast Move Generation

The AI asks for the legal plays of every position it meets, in every game it plays and in every search it runs, and the server builds a [legal-move graph](04-legal-move-graph.md) on every roll. `legal_plays(board, side, dice)` in `backgammon_engine.movegen` is the generator they use. It returns exactly what the reference generator returns (the same plays, written with the same moves, in the same order; see the [move rules](02-move-rules.md)), about twelve times faster, in pure Python. This page explains how it works, how it is checked against the reference, and how to run and read its benchmark.

## How the search works

`legal_plays` copies the position into two lists of counts, the mover's and its opponent's, each in its own pip numbers. It then searches depth first: it plays one die, then the next, on those lists, and takes each move back before it tries the next one.

```mermaid
flowchart LR
    node(["A position and the dice left"])
    moves["List the legal moves of the dice left, greatest first"]
    leaf(["A leaf: keep its play if its position is new"])
    move["Make the next move that ranks no higher than the last one"]
    deeper["Search the dice left from there, then unmake the move"]
    node --> moves
    moves -->|"no dice left, or no legal move"| leaf
    moves -->|"legal moves"| move
    move --> deeper
    deeper -->|"next move"| move
```

### Make and unmake

Making a move takes a checker off its point and puts it on its target, slot 0 when it bears off; a hit sends the opponent's blot to the opponent's bar. Unmaking a move does the same steps backwards, the last move first. The search builds no `Board` until it returns its plays: building and validating positions is what the reference generator spends most of its time on.

### Canonical order

The search ranks moves the way the canonical play does: by starting point, then by die. A move may follow another only if it ranks no higher. This loses no play. When a checker moves, and then another checker moves from a higher point (or from the same point with a higher die), the two moves can always be swapped:

- points that are closed stay closed during a play, since only blots can be hit, and whichever of the two moves lands first on a blot hits it;
- a checker on the bar forces both moves to be entries;
- bearing off with the second move needed every checker home already, which the first move's checker was;
- the first move cannot be a bear-off from the highest point with a larger die, since the second checker stood at least as high.

The swapped order is legal and reaches the same position, and it is a greater sequence. So the greatest sequence that reaches a position, its canonical play, never has a move followed by a higher one, and the search finds it.

For doubles, the starting points of the four moves never increase: four moves are tried in one order instead of up to 24. On the benchmark's workload the search meets exactly one leaf per play for doubles, against 9.6 without the rule, and 1.08 leaves per play for other rolls, against 1.84.

### The first leaf wins

Moves are listed greatest first: from the bar down, and from one point the higher die first. Searching depth first, the search therefore meets its leaves in decreasing order of their moves. The first leaf to reach a position carries the greatest sequence that reaches it, which is its canonical play; a later leaf that reaches the same position is ignored. The plays come out already sorted, greatest first, as the reference generator sorts them.

### The dice rules

A leaf uses as many dice as it has moves, or every die when it bears off the side's last checker. A leaf that uses fewer dice than the most found so far is ignored, and one that uses more drops everything found before it. When a roll that is not a double can be played with one die at most, only the plays of the higher die are kept, if there are any.

### What was measured

Every choice above was measured on positions from random games, against the reference generator and against variants of the search:

- **Shared checker moves.** Checker moves are immutable, so the search reuses one per starting point, die and hit flag. Building and validating a new one for every move considered made the search about 60% slower.
- **The final counts as the key.** Leaves are grouped by the final counts of both sides rather than by GNU Backgammon's position key. Equal counts and equal keys say the same thing for one variant, so the plays are the same; packing the key's bits for every leaf would cost more than the rest of the leaf's work.
- **Rejected.** Recording the last die's leaves without one more level of recursion saved 3%, and a precomputed table of moves instead of the shared ones saved nothing: neither was worth a less regular search.

A profile of the fast generator splits its time between the recursion (about a fifth), listing moves (a fifth), building the returned plays (a sixth), make and unmake (a sixth) and the leaves (an eighth). Further gains in pure Python would be a few percent each. A generator written in Rust, behind the same interface and checked against the reference, remains the contingency of the blueprint's Risk 2 if the AI ever needs much more.

## How it is checked

- **The differential property.** For generated positions and rolls, `legal_plays` returns exactly the tuple `reference_plays` returns: the same plays, the same moves in each play, the same order. It runs at the size of the active Hypothesis profile (100 examples locally, 2,000 in CI and 100,000 at night), and nearly half of its examples are doubles.
- **The golden positions.** All 61 goldens pass against both generators.
- **The properties.** Every move-generation property (maximal dice, the higher die, bar first, mirror symmetry, soundness, completeness, conservation, pip arithmetic, one play per position and the order of the dice) checks both generators on each example it draws.
- **Unit tests.** Purpose-built positions whose plays were worked out by hand (doubles played in many orders, bear-off edge cases, and the maximum-dice rule met in either order) for both generators, and make and unmake round trips on every golden position.

## The benchmark

### Running it

```bash
make bench
uv run python backend/engine/benchmarks/movegen_benchmark.py --games 50 --seed 7 --repeat 7
```

The benchmark, `backend/engine/benchmarks/movegen_benchmark.py`, plays 20 random games from the starting position with a seeded random generator (seed 2026): each turn rolls two dice and plays one of the legal plays, picked at random, until a side has borne off every checker. Every position and roll of those games is part of the workload: 2,342 of them, 363 of which are doubles. The benchmark first checks that the reference generator, the fast generator and the legal-move graph, whose leaves are the plays, return the same plays for every one of them, then times each of them on all of them, keeping the best of five runs, with the garbage collector paused. It uses only the standard library (`timeit`) and takes about nine seconds on the machine below.

`make check` never runs it: timings on shared CI runners are too noisy to assert on. The nightly workflow runs it and keeps its output.

### Reading the table

A header names the engine and Python versions, the platform and the workload; then each generator gets one row. The `graph` row times `play_graph`, which builds the whole legal-move graph the server sends after each roll; its plays are the graph's leaves.

| Column | What it shows |
|---|---|
| `all us/pos` | Microseconds per position and roll, over the whole workload |
| `doubles us/pos` | The same, over the doubles only: the slowest rolls |
| `positions/s` | Positions and rolls per second |
| `plays/s` | Legal plays found per second |
| `speed-up` | How many times faster than the reference generator, in the same run |

Absolute numbers depend on the machine and on what else it is doing; the speed-up, measured in the same run, is the figure to compare between machines. If the generators disagree on any position, the benchmark says on how many, times nothing and exits with status 1: run the differential tests.

### Baseline

Recorded on 2026-12-23 with `make bench` (20 games, seed 2026, best of 5 runs), on an Apple M4 Max with macOS 27.2.1 and CPython 3.13.15, after the `graph` row was added. Two runs in a row agreed within 2%; this is the first:

| Generator | all us/pos | doubles us/pos | positions/s | plays/s | speed-up |
|---|---|---|---|---|---|
| reference | 393.7 | 819.3 | 2,540 | 49,203 | 1.0x |
| fast | 32.2 | 88.0 | 31,045 | 601,446 | 12.2x |
| graph | 137.3 | 430.0 | 7,283 | 141,099 | 2.9x |

These numbers feed the performance targets that the product requirements leave open until a baseline exists (OQ-04). Update the table when a change moves them noticeably.
