# Bot Ladder

The platform's built-in opponents form a ladder, from a bot that plays at random to a neural network trained by self-play (FR-302). Each rung is measured against the one below it, and each plugs into the same two contracts: a bot that computes is a `Policy`, run as a seat by `PolicyAgent`; a bot that waits on the network is an `Agent` (see the [agent contracts](01-agent-contracts.md)). This page lists the rungs, what each adds and where it plugs in. The random, heuristic and PubEval bots exist today, and so does the Claude opponent, which plays in the arena until M5 brings it to players.

## The rungs

| Bot | Ticket or milestone | How it chooses a play | Cube | Contract |
|---|---|---|---|---|
| Random | BG-20, done | uniformly among the legal plays, from a seeded source | never doubles, always takes | `Policy` |
| Heuristic | BG-32, done | a hand-written evaluation of each resulting position, in pips (the race, blots and their shots, made points, primes, back checkers, the bar, the bear-off); ties go to the lowest play id (see the [heuristic bot](05-heuristic.md)) | the baseline rule: in a match, never when a win already gives the match and at once when the opponent's would; otherwise doubles only a won race and drops only a lost one, by the Keith count | `Policy` |
| PubEval | BG-33, done | Tesauro's published linear evaluation of each resulting position, with his race and contact weights: the standard benchmark (see [PubEval](06-pubeval.md)) | the same baseline as Heuristic | `Policy` |
| n-ply search | M3 | expectiminimax over the 21 distinct rolls, a top-8 filter at the root, batched evaluation and a transposition table | the baseline | `Policy` |
| TD-Gammon | M4 | a 196-80-5 network trained by self-play, at 0-ply and inside the n-ply search | `CubeStrategy`: Janowski for money games, match-equity take points for matches | `Policy` |
| Claude | BG-34, done (in the product in M5) | one Messages API call per play with a real choice, choosing among the numbered legal plays, with a one-line comment; the heuristic bot plays whenever Claude cannot (see the [Claude opponent](07-claude.md)) | the heuristic bot's baseline, with no call (ADR-014) | `Agent` |

Every policy bot answers resignation offers by the shared rule, until a bot can judge them with gammon chances (M4). None of them offers to resign.

## Where each bot plugs in

- **Policies** subclass `Policy`, stay picklable and stateless, and need only answer the questions they are asked. `policy_decision` settles forced decisions and resignation answers before asking them, and checks their answers. Large tables (PubEval's weights, the network's parameters) are configuration: each worker's copy loads or carries them.
- **The fallback chain.** Every `PolicyAgent` has a fallback policy for deadlines and failures. In production it is the heuristic bot, which decides in a fraction of a millisecond typically and in about a twentieth of a second in the worst position found (see the [heuristic bot](05-heuristic.md)). The Claude agent falls back to the heuristic bot on a refusal, a `max_tokens` stop, an invalid or out-of-range answer, a timeout after its retry, or any API error, and while it is unavailable (ADR-014).
- **Agents** implement `decide` directly. The Claude agent uses the same vocabulary: it skips forced decisions with `forced_decision`, numbers `request.plays` in its prompt, range-checks the answer with `request.allows`, and falls back through `policy_decision`. It waits on the network, not the CPU, so it needs no process pool, and it registers in the arena as `claude` when the `llm` extra is installed.

## Measuring bots

The [arena](04-arena.md) plays any two registered bots against each other, offline, in single money games without the cube, with seeded dice, and reports wins and points per game with their 95% intervals; BG-32's gate, for one, is read from `uv run backgammon-arena heuristic random --games 1000 --seed 1`. It runs on the engine and the decider only, through the same loop as the server's matches: `pending_decision`, a seat's decision, `to_command`. A duplicate-dice mode plays pairs of games with the same dice and swapped sides, which the M4 gating needs. Each bot joins the arena with one entry in its registry, under the name the command line uses.

The ladder's gates:

- Heuristic wins at least 90% against Random (BG-32): it won 998 of 1,000 games;
- PubEval beats Random with 95% confidence (BG-33): passed, with 994 wins in 1,000 games and a win-rate interval from 98.7% to 99.7%;
- the n-ply search beats its own 0-ply play (M3);
- a TD network is promoted only if it beats the champion with 95% confidence over 10,000 duplicate-dice games (M4).
