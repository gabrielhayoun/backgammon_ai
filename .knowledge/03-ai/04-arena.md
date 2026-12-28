# Arena

Every bot's strength is measured in the arena: `backgammon-arena`, an offline command line that pits two bots against each other with seeded dice, in money games or in matches to n points with the doubling cube, and reports who won, by how much, and how sure that is. `backgammon-arena roundrobin` plays every pair of several bots over worker processes and ranks them. `backgammon-arena ratings` rates the matches of its JSON log by the FIBS formula (BG-59; see [the ratings](15-ratings.md)). LLM bots play in it too, with `--record` writing every game and a spend cap guarding the cost (BG-82; see [LLM Players](16-llm-players.md)), and `backgammon-arena llm-report` reports a recorded tournament of them from its records alone (BG-83; see [the tournament](17-llm-tournament.md)). The arena also lets a person play a bot from the terminal. It runs on the engine, the match decider and the [agent contracts](01-agent-contracts.md) only: no server and no network, and only the round-robin and the ratings' PubEval measure start processes. This page explains how to run it, what it plays, what its numbers mean, how to add a bot, and how fast it is.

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
| `--games N` (`--matches N`) | how many games to play, or with `--length` how many matches | 100 games, or 1 when a person plays; 20 matches; whole pairs with `--duplicate` |
| `--seed S` | the seed of the dice and the bots | drawn at random, and printed in the report |
| `--duplicate` | play pairs of games, or of matches, with the same dice and the sides swapped | off |
| `--length N` | play matches to N points, with the Crawford rule | off: money games |
| `--cube` | let the bots turn the doubling cube | off |
| `--max-cube M` | the highest value the cube may reach; needs `--cube` | 64 |
| `--jacoby` | the Jacoby rule in money games; needs `--cube`, and no `--length` | off |
| `--json PATH` | write every match to a JSON file (matches only) | none |
| `--env-file PATH` | load the `BG_*` variables of a dotenv file, such as the API keys, without showing them (BG-82) | none |
| `--record DIR` | write every game to `DIR` as gzipped JSON Lines, with each LLM call's model, latency, tokens and cost (BG-82) | none |
| `--max-spend-usd N` | the most the LLM bots may spend, with the other runs of the same UTC day: no game starts once the largest so far would pass it (BG-82) | 100 |
| `--spend-ledger PATH` | the file that remembers each day's spend | `backgammon-ai/llm-spend.json` in the cache folder |

`--help` lists the registered bots. The report goes to standard output, and the same arguments and seed always print the same report. The timing goes to standard error, for example `1,000 games in 15.9 s: 63.0 games per second.`, since it can never be the same twice. The exit status is 0 when the run ends, 2 for a usage error, 3 when the spend cap stopped the run, and 130 after Ctrl-C, which still reports the games already completed.

## What a game is

The arena plays **single money games without the cube**. Each game is a fresh money session without the Jacoby rule and with a cube that can never be turned, played until its first game is won. It is worth what the decider scores: 1 point for a single game, 2 for a gammon, 3 for a backgammon.

- The ladder's first gate, "Heuristic wins at least 90% against Random over 1,000 games" (BG-32), is a per-game win rate. In matches it would vanish: a bot that wins nine games in ten wins nearly every 5-point match.
- The M4 gate is points per game, a money-play measure. In a match, a gammon is worth what the score makes it worth, and the Crawford rule changes the play.
- Without the cube, results measure checker play alone, the standard measure, and the one PubEval is known by. The bots of M2 share a baseline cube rule that BG-32 settles; the M4 cube strategy can be measured with a cube option then, without touching the game loop.
- A money session tells a match-aware bot (M4) that gammons count, which a 1-point match would deny.

The two contenders take turns at White: the first plays White in even games and Black in odd ones. By default nobody can double, and nobody can resign, so every game is played out.

## Matches and the cube

BG-31's money games stay the default, and stay the measure of checker play. The rules options change what is played, and the arena never writes a rule of its own: the options build the engine's `MatchSettings`, and the match decider decides the cube, the Crawford game and the score, as it does for the server (ADR-004).

```bash
uv run backgammon-arena heuristic pubeval --length 5 --cube --games 100 --seed 1 --duplicate
uv run backgammon-arena random random --cube --max-cube 8 --games 200 --seed 1
```

```text
heuristic against pubeval: 40 matches to 5 points from seed 1.
Matches to 5 points with the cube up to 64 and the Crawford rule; the first bot plays White in even matches and Black in odd ones.
Each pair of matches has the same dice in every game, by the game's number, with the sides swapped.

           Matches won  Win rate  95% interval    Games won  Game points
heuristic           18     45.0%  30.7% to 60.2%        133          153
pubeval             22     55.0%  39.8% to 69.3%        133          162

Points per match for heuristic: -0.100, 95% interval -0.445 to +0.245.
Game points per match for heuristic: -0.225, 95% interval -1.447 to +0.997.
Games played: 266, 6.7 per match.
A match is worth +1 to its winner and -1 to its loser.
Win-rate interval: Wilson score over the matches.
Points intervals: normal approximation over 20 pairs.
```

- **Matches.** `--length N` plays matches to N points with the Crawford rule, as the server's matches. A match is a session of games between the same two seats: each keeps its colour for every game, and the first plays White in even matches and Black in odd ones. A gammon or a cube can take the winner past N: the winner's score is at least N and the loser's is below it.
- **The cube.** `--cube` lets the bots double, up to `--max-cube` (BG-12's default of 64, PRD OQ-13; without `--cube` the maximum is 1, so no double is ever offered). The bots' `cube_action` and `respond_double` are asked at every cube decision the engine allows, and the bots that have only the baseline rule give the baseline's answers; the TD bots decide by the cube strategy ([cube strategy](14-cube-strategy.md)), and `td-0ply-baseline` and `td-1ply-baseline` are the same bots with the baseline rule, to measure it against. The Crawford game is played without the cube and the games after it with it, as the decider says. In money games the cube is a game's stake, and `--jacoby` adds the Jacoby rule.
- **Resignations.** Nobody resigns, as in BG-31: the policy bots never offer, and resignations belong to the server's game.
- **People.** A person at the terminal plays single money games without the cube only; the terminal does not tell the cube or the score yet.

Money games with the cube use the report of money games (wins, points per game and the interval over games, or over pairs), with a line that says how the cube is played. Matches use the numbers below.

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

**Matches.** The unit of a match is its result, not its games, which depend on each other through the score, the Crawford rule and the cube. A points-per-game interval over the games of matches would claim an independence they do not have, so a series of matches reports:

| Number | How it is computed | Interval |
|---|---|---|
| Matches won, win rate | the matches the first bot won, over the matches | Wilson over the matches |
| Points per match | the mean of +1 for a match won and -1 for one lost, which is `2 * win rate - 1` | normal approximation over the matches, or over the pairs with `--duplicate`, each pair counting the mean of its two matches |
| Game points per match | the first bot's final score minus the second's, averaged: how much matches are won by, with the cube and the gammons | the same |
| Games, games won, game points | what the games of all the matches add up to | none |

Points per match is what a rating or a match equity table is about; BG-58 reads it for matches, and points per game for money games with the cube.

## Duplicate dice

Luck dominates a single game of backgammon, so telling two close bots apart takes many games. Duplicate dice cancel most of that luck: games `2k` and `2k + 1` draw the **same opening roll and the same rolls, in the same order**, and the bots **swap colours** between them.

| Game | First bot plays | Dice |
|---|---|---|
| 0 | White | pair 0's |
| 1 | Black | pair 0's |
| 2 | White | pair 1's |
| 3 | Black | pair 1's |

The opening roll gives White's die first and Black's second, so the same opening makes the same colour start both games, and turns then alternate. Each colour therefore gets the same rolls in both games, and since the bots swap colours, each bot gets the rolls the other had. What remains between them is the difference in their play. The M4 gating plays 10,000 games as 5,000 pairs, and reads the points-per-game interval over pairs.

**Matches** work the same way, game by game: matches `2k` and `2k + 1` draw each game's dice from the same source, by the game's number in the match, and the bots swap colours. The first game of the two matches is the same game seen from both sides. Once the matches differ, their positions differ, so later games share the dice and not the plays: luck cancels as far as the bots' decisions let it, and the points interval is computed over the pairs. A deterministic bot played against itself gives mirrored matches, a property the tests use.

## Seeds

One integer seed gives every random source of a run, each a `random.Random` seeded with a string, which Python hashes with SHA-512 the same way on every machine:

- `"{seed}/dice/{unit}"` for the dice of each game, or of each pair with duplicate dice, so a game never depends on the games around it: game 37 is the same in a run of 100 games and in a run of 1,000;
- `"{seed}/bot/{position}"` for each bot, which is built once per run from it.

For matches, the sources are named by the unit (a match, or a pair of matches with duplicate dice) and the game's number in the match:

- `"{seed}/dice/{unit}/{game}"` for each game's dice;
- `"{seed}/bot/{unit}/{position}"` for each bot, which is **built when its unit starts**.

A unit's result therefore depends on the seed and the unit alone: not on the matches before it, nor on the process that plays it. BG-31's games keep building their bots once per run, so that its reports never changed. A bot whose `build` loads weights should cache them per process: the TD bots do (BG-56), through `champion_evaluator()`, so a round-robin worker reads the champion once, however many units it plays.

Policies are stateless (ADR-012), so a game depends only on its dice and its bots. Without `--seed`, the command draws a seed and prints it, so any run can be repeated. The same seed gives the same results for the same code: a change to a bot, or to the engine's states (whose text seeds the random bot's choices), changes them, so gates compare bots within one run.

## The round-robin

```bash
uv run backgammon-arena roundrobin random heuristic pubeval --length 5 --cube --matches 40 --duplicate --seed 1 --json ratings-input.json
```

```text
Round-robin of random, heuristic and pubeval: 40 matches to 5 points for each of 3 pairs, from seed 1.
...
Results by pair, from the first-named bot's side
Pair                 Matches won  Win rate  95% interval    Points per match  95% interval      Games
random v heuristic       0 of 40      0.0%  0.0% to 8.8%              -1.000  -1.000 to -1.000     65
random v pubeval         0 of 40      0.0%  0.0% to 8.8%              -1.000  -1.000 to -1.000     63
heuristic v pubeval     19 of 40     47.5%  32.9% to 62.5%            -0.050  -0.351 to +0.251    262

Ranking by share of matches won, all pairs pooled
#  Bot        Matches won  Win rate  95% interval    Points per match  95% interval
1  pubeval       61 of 80     76.2%  65.9% to 84.2%            +0.525  +0.315 to +0.735
2  heuristic     59 of 80     73.8%  63.2% to 82.1%            +0.475  +0.253 to +0.697
3  random         0 of 80      0.0%  0.0% to 4.6%              -1.000  -1.000 to -1.000
```

`roundrobin BOT BOT...` plays every pair of the listed bots, each for `--matches N` matches (20 by default) to `--length` points (5 by default), with the same rules options as the series command (`--cube`, `--max-cube`, `--duplicate`, `--seed`, `--json`) and `--workers K`. The report has a table by pair, from the first-named bot's side, and a ranking by each bot's share of the matches it played, with every interval, so that bots whose intervals overlap are visibly not separated. The ranking pools a bot's matches against every opponent; the Wilson and normal intervals are the ones of the matches' numbers above.

- **Pairs and their seeds.** A pair has its own seed, from the run's seed and the two names, so adding a bot to the list changes no other pair's matches. The JSON names each pair's seed: `backgammon-arena A B --length 5 --seed <pair's seed> --games N` replays the pair's matches (with the same rules options).
- **The schedule** goes round by round: round `r` holds unit `r` of every pair, the pairs in an order that the seed shuffles. The order is part of the result, since the sequential rating updates of [the ratings](15-ratings.md) (BG-59) depend on it, and a run cut short has about as many matches in each pair.
- **Workers.** Each unit is a task. One worker plays in this process; more spawn worker processes (ADR-012's start method) that know the built-in bots, build each unit's bots from the unit's sources and ignore Ctrl-C. The parent reads the results in schedule order, so the number of workers never shows in the report or the JSON: the same seed gives the same bytes with one worker and with fourteen. A registry of your own (tests, embedders) plays with one worker.
- **Money games (`--money`, BG-83).** `roundrobin ... --money --games N` plays N single money games for each pair instead of matches (no `--length`), in duplicate pairs with `--duplicate`: a unit is one game, or two games with the same dice and the sides swapped. The games run through the same units, so a field with an LLM bot plays them on threads, many at once, which the series command (one game after another) does not. The report speaks of games, and its points per game count a gammon as 2 and a backgammon as 3; `--json` writes the log with `"length": null`, which the ratings refuse (a money game has no length: `llm-report --ratings-log` makes a log they accept). A money session tells a model that gammons count, which a 1-point match would not.
- **Which bots.** Any registered bot, each listed once. An LLM bot (`claude`, `gpt-6-luna`...) plays too, though a model cannot repeat from a seed: the dice and the schedule repeat, its plays do not. A field with one runs its units on a pool of threads (four by default, `--workers`) that share one spend ledger, and `--record DIR` writes each pair's games to `FIRST-vs-SECOND-001.jsonl.gz`; see [LLM Players](16-llm-players.md). A log of such a run is rated with `--pubeval-games 0`.
- **Strategy notes (`--strategy none|rag|primer`, BG-86).** Gives the run's LLM bots strategy notes to read (see [LLM Strategy](18-llm-strategy.md)): `rag` puts the notes that fit each position in the decision, `primer` the whole corpus in the cached system prompt, `none`, the default, is the prompt as it was. It is an option of the run and changes no bot's name, so it changes neither the pairs' seeds, the dice nor the schedule: the games of a run with `--strategy rag` pair, game by game, with those of the same seed without it. A record whose bots read notes names the strategy in its header (none otherwise, so records made without it are unchanged), and the `series` command takes the same option.
- **A corpus of your own (`--strategy-corpus PATH`, BG-90).** With `--strategy rag`, the notes are looked up in a folder of `NN-topic.md` sections instead of the packaged ones, such as a book that `make book-corpus` cut into sections in the git-ignored `documents/` folder (see [Book RAG](22-book-rag.md)); a folder of such folders is all of them. The path is checked before any call, and it goes with `rag` only. The prompt's wording is the packaged notes' and only the sections differ. A record's header names the corpus by the folder's name and a hash of its sections (`strategy_corpus: {label, digest}`), never by its path or its text, and a run without the option writes the header it always did.
- **The engine's work (`--strategy advice|examples|explain`, BG-91).** Instead of notes, the LLM bots are handed an engine's work (see [LLM with the Engine](23-llm-with-the-engine.md)): `advice` puts the top three plays of a TD bot (`--advisor BOT`, a TD bot at 0 or 1 ply, `td-expert-deep-1ply` by default) in each decision, with their equities and chances, and the model chooses; `examples` puts the three closest positions with the same roll from a bank of solved positions (`--examples-bank PATH`, a file that `backend/ai/scripts/example_bank.py` writes from recorded games); `explain` plays the engine's first play and keeps the model's comment, which explains it. The source is loaded before any call, and a record's header names it by a label and a hash.
- **Ctrl-C** stops the run and reports the matches finished, a prefix of the schedule, with status 130; the JSON holds the same prefix.

### The JSON log

`--json PATH` writes version 1 of one document, for the series command (one pair) and for the round-robin. The header and the pairs are compact and each match has a line of its own, in schedule order; nothing in it depends on the clock or the machine.

```json
{
  "version": 1,
  "seed": 1,
  "length": 5,
  "crawford": true,
  "jacoby": false,
  "max_cube": 64,
  "duplicate": true,
  "matches_per_pair": 40,
  "bots": ["random", "heuristic", "pubeval"],
  "pairs": [
    {"first": "random", "second": "heuristic", "seed": 1234567}
  ],
  "matches": [
    {"order": 0, "first": "random", "second": "heuristic", "index": 0, "white": "random", "winner": "heuristic", "first_score": 1, "second_score": 5, "games": 3}
  ]
}
```

`order` is the match's place in the schedule, `index` its number within its pair, `white` the bot that played White, `winner` a bot's name, the scores the final scores and `games` the number of games. A bot played against itself in the series command is labelled `(1)` and `(2)`, as in the report.

`backgammon-arena ratings LOG` reads this document back (`arena/match_log.py`: it refuses a version it does not know, a field that is missing or unknown, a bot that is not listed, a winner who did not play, a log of money games, and matches whose `order` does not run from 0 without a gap) and rates its matches in `order`, whatever the order of its lines: see [the ratings](15-ratings.md).

## Reporting a recorded tournament

```bash
uv run backgammon-arena llm-report runs/records --judgments runs/judgements.jsonl.gz --results runs/results.json --ratings-log runs/log.json
```

`llm-report PATH...` reads the records that `--record` wrote (files, or folders of them at any depth; money games only) and prints, as Markdown, each bot's points per game with its 95% interval, the head-to-head records, what each model's calls cost and how long they took, and how much equity each of its plays gave away against the TD champion's judgement, with its largest mistakes and the model's comment on them. Nothing is played and no model is asked, so a report can be made again whenever a record is added; `--judgments` keeps the judge's valuations between runs, `--plies`, `--top-k` and `--sample` set its search, `--no-judge` leaves the move quality out, `--results` writes the figures as JSON, and `--ratings-log` writes the games as a log of 1-point matches for `ratings`. The method, and the first tournament it reported, are in [the tournament](17-llm-tournament.md) (BG-83).

A record whose header names a strategy is read with its model bots labelled `MODEL [STRATEGY]` (for example `claude-haiku-5-5 [rag]`), so the tables list a bot with and without notes side by side, and the report adds a section, *Against the same model without strategy notes*: for each such bot and opponent, the points per game over the units of the same dice (the paired difference with its 95% interval) and, when the judge ran, the difference of the two bots' equity lost per play with its interval, their blunders and their share of plays that hit (BG-86). A run over a corpus of its own (`--strategy-corpus`) is labelled `MODEL [rag:LABEL]`, and the section sets it against the same model without notes and, when its run is among the records, against `MODEL [rag]` (BG-90).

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

An agent bot that makes billed calls also gives `instrumented`, a builder that takes the run's `Instruments` (the collector that holds each call for its recorded step, and the spend ledger that charges and stops it); the LLM bots of `arena/llm_bots.py` are built so, and the registry lists them from its table of models.

The built-in entries, in the order `--help` lists them, are `random`, `heuristic`, `pubeval`, the search bots on the heuristic evaluator (`heuristic-0ply`, `heuristic-1ply`, `heuristic-2ply`), the same search on the committed TD champion (`td-0ply`, `td-1ply`, `td-2ply`, BG-56, which decide the cube by the [cube strategy](14-cube-strategy.md), and `td-0ply-baseline` and `td-1ply-baseline`, the same bots with the baseline cube rule, BG-58), three bots for each named TD model whose folder exists (`td-raw-80-0ply`, `td-expert-80-1ply` and so on, BG-87; see [TD Variants](19-td-variants.md)) and, when the `llm` extra is installed, the LLM bots, always last: `claude`, `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`, `chatgpt`, `gpt-6-3-astra` and `gpt-6-luna` (BG-34, BG-82; see [LLM Players](16-llm-players.md)). The TD bots import numpy only when one is built, so the other bots never pay for it, and a champion that cannot be read is a usage error (status 2) that names the file.

Adding one is a new entry: the game loop never changes. A series of matches and a round-robin build a bot for each unit, from that unit's source. The loop asks every bot through one synchronous interface, a **seat**:

- a policy's seat calls `policy_decision` in-process, with no pool and no deadline;
- an agent's seat runs the agent's `decide` on the event loop of one `asyncio.Runner` shared by the whole run, so an agent that keeps a network client bound to its loop always finds the same one. There is no deadline: an agent keeps its own timeouts;
- a person's seat reads the terminal.

Forced decisions are taken by the loop itself, so bots and people are only asked real choices. Tests run the command through `main(argv, registry=..., stdin=..., stdout=..., stderr=...)`, and add a bot with `REGISTRY.with_bot(...)`; the fake-client run of `claude` replaces the built-in entry instead, since a registry refuses a name twice (see the [Claude opponent](07-claude.md)). The library underneath is public too: `play_series` plays a series and yields each game's record, and `summarize` sums records up, which the M4 gating reuses; `play_matches` and `summarize_matches` do the same for matches, `play_round_robin` and `standings` for a round-robin, and `matches_json` writes a log.

```mermaid
flowchart LR
    series["play_series, play_matches"] --> game["play_session: a new money game or match"]
    robin["play_round_robin"] -->|one unit per task| series
    game --> request["pending_decision"]
    request -->|none: next opening roll| decider["MatchDecider"]
    request -->|forced| command["to_command"]
    request -->|a real choice| seat["Seat: policy, agent or person"]
    seat --> command
    command --> decider
    decider -->|events| observer["Observer: the narrator"]
    decider -->|GameWon| record["GameRecord, MatchRecord"]
    record --> summary["summarize, summarize_matches, format_report"]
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

**Matches and the round-robin** (BG-57), on a 14-processor laptop at a load average of 4 to 6:

| Run | Result |
|---|---|
| Heuristic against PubEval, 100 matches to 5 points, without the cube | 586 games in 6.1 s: 16.4 matches per second |
| The same with `--cube` | 675 games in 6.4 s: 15.6 matches per second. The cube costs little because these bots double only in races; the games are a few more |
| Round-robin of Random, Heuristic and PubEval, 100 matches a pair, with the cube, 1 worker | 300 matches (1,000 games) in 9.3 s |
| the same with 2 workers | 4.9 s |
| the same with 4 workers | 2.7 s |
| the same with 14 workers | 3.3 s: starting fourteen interpreters costs about a second, which a run this short does not earn back |

Every run above gives the same JSON file byte for byte. Workers start up in about a second each, in parallel: use `--workers` below the processor count for short runs, and the default for runs of minutes. A match between fast bots takes a tenth of a second or less, and a match to 5 points is about 6 games.

## How it is tested

- **Statistics** against known values: published Wilson intervals and hand-computed means; and properties: the Wilson interval stays within 0 and 1, holds the observed rate, and mirrors itself for the failures.
- **Notation**: each format, every accepted way of typing a play, every refusal; and properties on drawn positions: every legal play is found from its own notation, also with its moves reversed, and the notation is exactly what the engine's tests write.
- **The board text**: golden boards, and the property that a board seen by Black is its flip seen by White with the colours swapped.
- **Games and series**: a tied opening is rolled again, forced decisions never reach a seat, nobody can double, the observer sees every event, the bound stops an endless game, seats alternate colours, the same seed gives the same games, and the games of a duplicate pair draw the same dice with the colours swapped.
- **The summary and its text**: tallies, rates, intervals over games and over pairs, and the full text of a report.
- **The command line**: smoke runs, twice identical; a drawn seed that repeats its run; usage errors; an agent bot through `main`; a scripted person who plays a whole game, or quits; and interrupted runs, which report their completed games and leave an unfinished pair out.
- **Random against Random**: over 200 games, both intervals contain the even result.
- **Sessions and matches**: scripted cube turns (a dropped double scores the cube before the double, a taken one doubles the stakes, the cube stops at its maximum), the Crawford game without the cube and the games after it with it, forced decisions never reaching a seat, a tied opening in a later game, and the step bound counting each game of a match. Properties on generated matches: each side's score is the sum of its games' points, the winner reaches the length with its last game and the loser does not, every game is a level at a power-of-two cube within the maximum, and the Crawford game is played without the cube. A deterministic bot against itself plays mirrored matches in a duplicate pair.
- **Match statistics and the log**: tallies and intervals over matches and over pairs, the text of a report, and the JSON log's exact bytes.
- **Recording and the guard** (BG-82): a recorded series and round-robin read back and replayed with the engine to their final position, byte-identical policy-only records whatever the number of workers, the spend cap stopping a series and a round-robin before a game and inside one, the daily ledger, thread results in order, and fake LLM bots through the real commands; see [LLM Players](16-llm-players.md).
- **Money games and the report** (BG-83): a round-robin of single money games in duplicate pairs, equal with one worker and with two, recorded and replayed to the final position; the ledger saving from many threads at once without losing a dollar; the report's reading of records, its results, costs and latencies, the judge's replay of each decision with the engine and its equity lost, the cache of valuations, and the `llm-report` command with its usage errors; see [the tournament](17-llm-tournament.md).
- **The round-robin**: every pair once in each round, a schedule that depends on the seed alone, pairs that do not change when a bot is added, one worker and two giving equal logs, a pair equal to the series command run with the pair's seed, an interrupted run reporting a prefix of the schedule, the ranking and the refusals (unknown bots, a registry of your own with workers).
- **Golden reports**: BG-31's invocations print the same text as before matches existed (`backend/ai/tests/golden/`, made by the code before BG-57).
- **Import contracts**: the arena never imports the policy pool or the policy agent, only its round-robin imports `concurrent` and `multiprocessing`, and only the offline training package imports the arena (its learning curve plays the network against PubEval in duplicate pairs, BG-54).
