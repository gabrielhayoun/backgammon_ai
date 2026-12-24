# Arena

Every bot's strength is measured in the arena: `backgammon-arena`, an offline command line that pits two bots against each other with seeded dice, and reports who won, by how much, and how sure that is. It also lets a person play a bot from the terminal. It runs on the engine, the match decider and the [agent contracts](01-agent-contracts.md) only: no server, no process pool, no network. This page explains how to run it, what it plays, what its numbers mean, how to add a bot, and how fast it is.

## Running it

```bash
uv run backgammon-arena random random --games 1000 --seed 1
```

```text
random (1) against random (2): 1,000 games from seed 1.
Single money games without the cube; the players take turns at White.
Each game has its own dice.

            Wins  Win rate  95% interval    Gammons  Backgammons  Points
random (1)   522     52.2%  49.1% to 55.3%      181          132     967
random (2)   478     47.8%  44.7% to 50.9%      158          147     930

Points per game for random (1): +0.037, 95% interval -0.091 to +0.165.
Win-rate interval: Wilson score.
Points interval: normal approximation over 1,000 games.
```

| Argument | Meaning | Default |
|---|---|---|
| `FIRST`, `SECOND` | the contenders: a registered bot, or `human` for a person at the terminal | required |
| `--games N` | how many games to play | 100, or 1 when a person plays; whole pairs with `--duplicate` |
| `--seed S` | the seed of the dice and the bots | drawn at random, and printed in the report |
| `--duplicate` | play pairs of games with the same dice and the sides swapped | off |

`--help` lists the registered bots. The report goes to standard output, and the same arguments and seed always print the same report. The timing goes to standard error, for example `1,000 games in 15.9 s: 63.0 games per second.`, since it can never be the same twice. The exit status is 0 when the run ends, 2 for a usage error, and 130 after Ctrl-C, which still reports the games already completed.

## What a game is

The arena plays **single money games without the cube**. Each game is a fresh money session without the Jacoby rule and with a cube that can never be turned, played until its first game is won. It is worth what the decider scores: 1 point for a single game, 2 for a gammon, 3 for a backgammon.

- The ladder's first gate, "Heuristic wins at least 90% against Random over 1,000 games" (BG-32), is a per-game win rate. In matches it would vanish: a bot that wins nine games in ten wins nearly every 5-point match.
- The M4 gate is points per game, a money-play measure. In a match, a gammon is worth what the score makes it worth, and the Crawford rule changes the play.
- Without the cube, results measure checker play alone, the standard measure, and the one PubEval is known by. The bots of M2 share a baseline cube rule that BG-32 settles; the M4 cube strategy can be measured with a cube option then, without touching the game loop.
- A money session tells a match-aware bot (M4) that gammons count, which a 1-point match would deny.

The two contenders take turns at White: the first plays White in even games and Black in odd ones. Nobody can double, and nobody can resign, so every game is played out.

## The numbers

| Number | How it is computed | Read it as |
|---|---|---|
| Wins, win rate | the games each bot won, over the games played | the gates of BG-32 and BG-33 |
| 95% interval of the win rate | the **Wilson score interval** over the games | BG-33 passes when its lower end is above 50% |
| Gammons, backgammons | the games each bot won at those levels | how lopsided the wins are |
| Points | the points each bot won | |
| Points per game | the first bot's points won minus lost, over the games | the M4 gate |
| 95% interval of points per game | the **normal approximation** over the games, or over the pairs with `--duplicate` | M4 passes when its lower end is above 0 |

- The Wilson interval keeps its coverage near 0% and 100%, where a bot that wins nine games in ten sits, and never leaves them. The simpler Wald interval shrinks to a single point when a bot wins every game.
- Points per game is a mean of small, bounded values (at most 3 a game), so over hundreds of games the normal approximation, `mean ± 1.96·s/√n`, is sound. With fewer than two units there is no interval, and the report says so.
- With duplicate dice the games of a pair are not independent, so the points interval is computed over the pairs, each counting the mean of its two games. The win-rate interval still treats the games as independent, which is conservative when the games of a pair tend to go opposite ways, as duplicate dice make them.

## Duplicate dice

Luck dominates a single game of backgammon, so telling two close bots apart takes many games. Duplicate dice cancel most of that luck: games `2k` and `2k + 1` draw the **same opening roll and the same rolls, in the same order**, and the bots **swap colours** between them.

| Game | First bot plays | Dice |
|---|---|---|
| 0 | White | pair 0's |
| 1 | Black | pair 0's |
| 2 | White | pair 1's |
| 3 | Black | pair 1's |

The opening roll gives White's die first and Black's second, so the same opening makes the same colour start both games, and turns then alternate. Each colour therefore gets the same rolls in both games, and since the bots swap colours, each bot gets the rolls the other had. What remains between them is the difference in their play. The M4 gating plays 10,000 games as 5,000 pairs, and reads the points-per-game interval over pairs.

## Seeds

One integer seed gives every random source of a run, each a `random.Random` seeded with a string, which Python hashes with SHA-512 the same way on every machine:

- `"{seed}/dice/{unit}"` for the dice of each game, or of each pair with duplicate dice, so a game never depends on the games around it: game 37 is the same in a run of 100 games and in a run of 1,000;
- `"{seed}/bot/{position}"` for each bot, which is built once per run from it.

Policies are stateless (ADR-012), so a game depends only on its dice and its bots. Without `--seed`, the command draws a seed and prints it, so any run can be repeated. The same seed gives the same results for the same code: a change to a bot, or to the engine's states (whose text seeds the random bot's choices), changes them, so gates compare bots within one run.

## Playing a bot yourself

```bash
uv run backgammon-arena human random
```

`human` seats you instead of a bot, as either contender; `human human` is a hot-seat game. The arena tells each game as it goes, by colour (White's checkers are `X`, Black's `O`), and before each of your choices shows the board from your side, with your home board at the bottom right, the dice (high die first), and your legal plays. The start of a session, piped from a script with `--seed 30`:

```text
Game 1 of 1. White (X): human. Black (O): random.
Opening roll: White 6, Black 1. White plays first.

 13 14 15 16 17 18      19 20 21 22 23 24
+------------------+---+------------------+
| X           O    |   | O              X |
| X           O    |   | O              X |
| X           O    |   | O                |
| X                |   | O                |
| X                |   | O                |
|                  |BAR|                  |
| O                |   | X                |
| O                |   | X                |
| O           X    |   | X                |
| O           X    |   | X              O |
| O           X    |   | X              O |
+------------------+---+------------------+
 12 11 10  9  8  7       6  5  4  3  2  1
X: 0 on the bar, 0 off, 167 pips. O: 0 on the bar, 0 off, 167 pips.
White to play 6-1:
   1. 24/18 24/23
   2. 24/18 8/7
   3. 24/18 6/5
   4. 24/23 13/7
   5. 24/23 8/2
   6. 13/7 8/7
   7. 13/7 7/6
   8. 13/7 6/5
   9. 8/2 8/7
  10. 8/2 6/5
Your play: 8/7 13/7
White plays 13/7 8/7.
Black rolls 6-1.
Black plays 24/23 8/2.
White rolls 6-4.
```

Type a play's number, or its moves in notation:

- a move is its start and its end in your own numbering, `13/7`; `bar` starts a move from the bar and `off` ends a bear-off: `bar/22`, `6/off`;
- the moves may come in any order, hit marks (`*`) are optional, and one checker's moves may be chained (`24/18/13`) or joined (`24/13`), unless that could name two plays, one hitting on the way and one not;
- `q` quits; the games already completed are reported.

Forced plays and rolls are made for you. You never move a checker on a board of your own: whatever you type is matched against the legal plays the engine lists, and the decider checks the play again (ADR-003, ADR-004). When the input is not a terminal, such as a script piped in, each answer is written after its prompt, so a scripted session reads like a played one.

## Adding a bot

Bots are registered by name in `REGISTRY`, in `backgammon_ai.arena.registry`. An entry is a `PolicyBot` or an `AgentBot`: a name to type on the command line, a one-line summary for `--help`, and a `build` function that makes the bot from a seeded `random.Random`, once per run.

```python
PolicyBot(name="random", summary="...", build=RandomPolicy)
PolicyBot(name="heuristic", summary="...", build=lambda _: HeuristicPolicy())
AgentBot(name="claude", summary="...", build=lambda _: ClaudeAgent(...))
```

Adding one is a new entry: the game loop never changes. The loop asks every bot through one synchronous interface, a **seat**:

- a policy's seat calls `policy_decision` in-process, with no pool and no deadline;
- an agent's seat runs the agent's `decide` on the event loop of one `asyncio.Runner` shared by the whole run, so an agent that keeps a network client bound to its loop always finds the same one. There is no deadline: an agent keeps its own timeouts;
- a person's seat reads the terminal.

Forced decisions are taken by the loop itself, so bots and people are only asked real choices. Tests run the command through `main(argv, registry=..., stdin=..., stdout=..., stderr=...)`, and add a bot with `REGISTRY.with_bot(...)`; the fake-client run of `claude` replaces the built-in entry instead, since a registry refuses a name twice (see the [Claude opponent](07-claude.md)). The library underneath is public too: `play_series` plays a series and yields each game's record, and `summarize` sums records up, which the M4 gating reuses.

```mermaid
flowchart LR
    series["play_series"] --> game["play_game: a new money session"]
    game --> request["pending_decision"]
    request -->|none: next opening roll| decider["MatchDecider"]
    request -->|forced| command["to_command"]
    request -->|a real choice| seat["Seat: policy, agent or person"]
    seat --> command
    command --> decider
    decider -->|events| observer["Observer: the narrator"]
    decider -->|GameWon| record["GameRecord"]
    record --> summary["summarize, format_report"]
```

## Speed

1,000 Random-against-Random games, each about 190 decisions, take 16 to 19 s on a laptop at a load average of 5 to 6 (53 to 63 games per second), and 23 to 29 s when other jobs keep it busier (a load average of 6 to 8). Profiling shows where the time goes:

| Where | Share of the time |
|---|---|
| Generating the legal plays (`legal_plays`), three times a turn: the decider checks whether a roll passes the turn, `pending_decision` lists the plays, and the decider finds the submitted play | about 65% |
| Applying plays (`apply_play`), twice a play: the decider checks whether the play ends the game, then folds it | about 22% |
| The random bot's choices | about 6% |
| The arena's own loop, records and report | a few percent |

The arena is therefore not where to optimise: the engine is, and the server would gain as much. Memoising `legal_plays` by board, side and dice, or letting the decider reuse the plays it has already generated, would make a random game about 40% faster. That belongs to an engine ticket.

## How it is tested

- **Statistics** against known values: published Wilson intervals and hand-computed means; and properties: the Wilson interval stays within 0 and 1, holds the observed rate, and mirrors itself for the failures.
- **Notation**: each format, every accepted way of typing a play, every refusal; and properties on drawn positions: every legal play is found from its own notation, also with its moves reversed, and the notation is exactly what the engine's tests write.
- **The board text**: golden boards, and the property that a board seen by Black is its flip seen by White with the colours swapped.
- **Games and series**: a tied opening is rolled again, forced decisions never reach a seat, nobody can double, the observer sees every event, the bound stops an endless game, seats alternate colours, the same seed gives the same games, and the games of a duplicate pair draw the same dice with the colours swapped.
- **The summary and its text**: tallies, rates, intervals over games and over pairs, and the full text of a report.
- **The command line**: smoke runs, twice identical; a drawn seed that repeats its run; usage errors; an agent bot through `main`; a scripted person who plays a whole game, or quits; and interrupted runs, which report their completed games and leave an unfinished pair out.
- **Random against Random**: over 200 games, both intervals contain the even result.
- **Import contracts**: the arena never imports the process pool, and nothing imports the arena.
