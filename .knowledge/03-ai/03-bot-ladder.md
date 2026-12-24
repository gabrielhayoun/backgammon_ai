# Bot Ladder

The platform's built-in opponents form a ladder, from a bot that plays at random to a neural network trained by self-play (FR-302). Each rung is measured against the one below it, and each plugs into the same two contracts: a bot that computes is a `Policy`, run as a seat by `PolicyAgent`; a bot that waits on the network is an `Agent` (see the [agent contracts](01-agent-contracts.md)). This page lists the rungs, what each adds and where it plugs in. Random and PubEval exist today.

## The rungs

| Bot | Ticket or milestone | How it chooses a play | Cube | Contract |
|---|---|---|---|---|
| Random | BG-20, done | uniformly among the legal plays, from a seeded source | never doubles, always takes | `Policy` |
| Heuristic | BG-32, M2 | a hand-written evaluation of each resulting position (pip count, blots, made points, primes, anchors), with a deterministic tie-break | a documented baseline rule, settled in its spec | `Policy` |
| PubEval | BG-33, done | Tesauro's published linear evaluation of each resulting position, with his race and contact weights: the standard benchmark (see [PubEval](05-pubeval.md)) | the same baseline as Heuristic: never doubles, always takes | `Policy` |
| n-ply search | M3 | expectiminimax over the 21 distinct rolls, a top-8 filter at the root, batched evaluation and a transposition table | the baseline | `Policy` |
| TD-Gammon | M4 | a 196-80-5 network trained by self-play, at 0-ply and inside the n-ply search | `CubeStrategy`: Janowski for money games, match-equity take points for matches | `Policy` |
| Claude | BG-34, M2 (in the product in M5) | one Messages API call per decision, choosing among the numbered legal plays, with a one-line comment | settled in ADR-014 | `Agent` |

Every policy bot answers resignation offers by the shared rule, until a bot can judge them with gammon chances (M4). None of them offers to resign.

## Where each bot plugs in

- **Policies** subclass `Policy`, stay picklable and stateless, and need only answer the questions they are asked. `policy_decision` settles forced decisions and resignation answers before asking them, and checks their answers. Large tables are data that each worker's copy can reach: PubEval's weights are constants of its module, which a worker imports with the class; the network's parameters (M4) will be loaded or carried by each copy.
- **The fallback chain.** Every `PolicyAgent` has a fallback policy for deadlines and failures. In production it is the heuristic bot, which must therefore decide well inside the deadline; its spec measures it (BG-32). The Claude agent falls back to the heuristic bot on a refusal, an invalid answer, a timeout or any API error (ADR-014, planned).
- **Agents** implement `decide` directly. The Claude agent uses the same vocabulary: it skips forced decisions with `forced_decision`, numbers `request.plays` in its prompt, range-checks the answer with `request.allows`, and falls back through `policy_decision`. It waits on the network, not the CPU, so it needs no process pool.

## Measuring bots

The [arena](04-arena.md) plays any two registered bots against each other, offline, in single money games without the cube, with seeded dice, and reports wins and points per game with their 95% intervals; BG-32's gate, for one, is read from `uv run backgammon-arena heuristic random --games 1000 --seed 1`. It runs on the engine and the decider only, through the same loop as the server's matches: `pending_decision`, a seat's decision, `to_command`. A duplicate-dice mode plays pairs of games with the same dice and swapped sides, which the M4 gating needs. Each bot joins the arena with one entry in its registry, under the name the command line uses.

The ladder's gates:

- Heuristic wins at least 90% against Random (BG-32);
- PubEval beats Random with 95% confidence (BG-33): passed, with 994 wins in 1,000 games and a win-rate interval from 98.7% to 99.7%;
- the n-ply search beats its own 0-ply play (M3);
- a TD network is promoted only if it beats the champion with 95% confidence over 10,000 duplicate-dice games (M4).
