# LLM with the Engine

What does a language model do best in a game that a small neural network plays far better? BG-83 measured the gap: every Claude model loses to TD-Gammon. BG-86 and BG-90 gave the models knowledge (notes written for this project, then a real book), and the owner's last test gave them notes written from free expert articles: none of it closed the gap. BG-91 changes the question from knowledge to roles. It hands the models the engine's work in three ways (its advice, solved examples, or its own play to explain), records them against the strongest network, and plays every trained network against every other to say which one that is.

This page gives the verdict, the tournament of the networks, the three roles and how they reach the model, the design of the experiment, the results (points, how often the models followed the engine, the judge's view, the cost, the explanations), what the numbers say, the caveats and the commands to reproduce it.

## The verdict in short

- **The best network is TD Expert Deep at 1 ply.** In 90,000 cubeless money games, 2,000 for each of the 45 pairs of the ten network bots, it scores **+0.100 points a game** against the field (95% interval +0.082 to +0.118), ahead of TD Expert 80 (+0.075) and TD Expert 160 (+0.066) at 1 ply. Head to head it is level with the champion at 1 ply (-0.009 points a game for the champion, interval -0.062 to +0.045): it beats the weaker bots by more. Every 1-ply bot ranks above every 0-ply bot.
- **Handed the engine's analysis, every model plays as well as the engine.** Haiku, Sonnet and Opus chose the engine's first play in **98.0% to 99.7%** of their decisions; the judge finds them losing 5.7 to 6.1 thousandths of a point a play, the engine itself 6.2. Haiku, alone on the same dice, loses **1.48 points a game** to TD Expert Deep; with its advice it is level (+0.00), a paired gain of **+1.48 points a game** (+1.09 to +1.87).
- **The models add cost, not strength, to the engine's decision.** Their few overrides (12 of 1,270 for Haiku, 3 of 659 for Sonnet, 8 of 395 for Opus) moved nothing the judge can see. And the tool made them cheaper: with the analysis in hand, a model writes 50 to 80 output tokens a call instead of 400 to 1,000, answers in 1 to 2 seconds instead of 5 to 13, and costs **four to six times less** a game (Opus: 0.085 dollars instead of 0.47). The engine's own decision costs nothing but 15 to 60 milliseconds of a processor.
- **The tool's quality is what sets the level.** With the 0-ply TD Expert 80 as its advisor, Haiku followed it as faithfully (99.7%) and lost 9.3 thousandths a play instead of 5.7, the weaker engine's level.
- **Solved examples do not transfer.** Shown the three closest positions with the same roll from a bank of 10,312 positions the engine solved, the models played as they do alone: Haiku -1.47 points a game (alone -1.48), Sonnet -1.79, Opus -0.81; the judge's equity lost is within the intervals of the models alone. Only 3% of Haiku's positions had an exact match: an LLM's games leave the engine's positions within a few moves.
- **Explaining is the role the engine cannot fill.** In `explain`, the engine plays and the model says why: "Making the 7-point with 13/7 8/7 builds a strong block against the checker on our 1-point; it beats running a back checker, keeping about 50% wins." Opus writes such a line for half a cent, Haiku for a hundredth of a cent. The words are fluent, and not all of them are faithful (see the caveats).

## The tournament of the networks

The five networks of [TD Variants Results](20-td-variants-results.md), each at 0 and at 1 ply, played every pair: 2,000 cubeless money games a pair, in duplicate pairs (the same dice, the sides swapped), from seed 20261228, 90,000 games in 52 minutes on ten worker processes. BG-88's ratings (5-point matches with the cube, 60 a pair) could not separate the 1-ply bots; these games can.

| # | Bot | Games won | Win rate | Points a game against the field | 95% interval |
|---|---|---|---|---|---|
| 1 | `td-expert-deep-1ply` | 9,622 of 18,000 | 53.5% | +0.100 | +0.082 to +0.118 |
| 2 | `td-expert-80-1ply` | 9,533 of 18,000 | 53.0% | +0.075 | +0.057 to +0.093 |
| 3 | `td-expert-160-1ply` | 9,430 of 18,000 | 52.4% | +0.066 | +0.048 to +0.083 |
| 4 | `td-1ply` (the champion) | 9,285 of 18,000 | 51.6% | +0.042 | +0.024 to +0.060 |
| 5 | `td-raw-160-1ply` | 9,106 of 18,000 | 50.6% | +0.033 | +0.014 to +0.051 |
| 6 | `td-expert-deep-0ply` | 8,890 of 18,000 | 49.4% | -0.024 | -0.042 to -0.006 |
| 7 | `td-expert-80-0ply` | 8,870 of 18,000 | 49.3% | -0.034 | -0.052 to -0.016 |
| 8 | `td-expert-160-0ply` | 8,765 of 18,000 | 48.7% | -0.041 | -0.059 to -0.023 |
| 9 | `td-raw-160-0ply` | 8,263 of 18,000 | 45.9% | -0.100 | -0.119 to -0.082 |
| 10 | `td-0ply` (the champion) | 8,236 of 18,000 | 45.8% | -0.115 | -0.134 to -0.097 |

Head to head, from the first bot's side (2,000 games each):

| Pair | Points a game | 95% interval |
|---|---|---|
| `td-1ply` against `td-expert-deep-1ply` | -0.009 | -0.062 to +0.045 |
| `td-expert-80-1ply` against `td-expert-deep-1ply` | -0.022 | -0.074 to +0.030 |
| `td-expert-160-1ply` against `td-expert-deep-1ply` | -0.038 | -0.091 to +0.014 |
| `td-raw-160-1ply` against `td-expert-deep-1ply` | -0.083 | -0.138 to -0.028 |
| `td-expert-deep-0ply` against `td-expert-deep-1ply` | -0.126 | -0.177 to -0.074 |
| `td-0ply` against `td-1ply` | -0.101 | -0.155 to -0.046 |
| `td-0ply` against `td-expert-deep-0ply` | -0.055 | -0.111 to +0.001 |

- **A ply of search is worth more than the inputs.** Every network gains 0.11 to 0.16 points a game against the field from its 1-ply search; the expert inputs add 0.06 to 0.09 at 0 plies and 0.02 to 0.07 at 1 ply, as BG-88's gates and ratings suggested.
- **The ranking is about the field, not one opponent.** The expert networks at 1 ply are level with the champion head to head and beat the weaker bots by more, which makes them first against the field. BG-88's verdict stands: the inputs helped, the size did not.

The report and the log: `.knowledge/03-ai/extras/llm-engine-2026-12/td-tournament/`.

## The three roles

Each is a strategy of the arena and the agent, beside BG-86's `rag` and `primer` (see [Arena](04-arena.md)): a word of `--strategy`, and its source, checked before any call and named in each record's header by a label and a hash.

| Strategy | Who decides | What the model is shown | Its source |
|---|---|---|---|
| `advice` | the model | the engine's top three plays, best first, each with its equity, how much less than the first's, and the network's chances of a win and of a gammon after it | `--advisor BOT`, a TD bot at 0 or 1 ply (`td-expert-deep-1ply` by default) |
| `examples` | the model | the three positions closest to the decision's with the same roll, each with the engine's best play there and what its next best play gives away | `--examples-bank PATH`, a bank of solved positions |
| `explain` | the engine (its first play is always played) | the same analysis as `advice`; the model's comment explains the play to a person learning the game | `--advisor BOT` |

- **The advisor** (`backend/ai/src/backgammon_ai/arena/llm_aids.py`) values every legal play with the judge's search over the network, no play filtered at the root, so its ranking is the judge's for the same network and depth; the chances come from the network on the position after the play. A decision takes 15 to 60 milliseconds at 1 ply.
- **The bank** holds 10,312 positions from 240 games of `td-expert-deep-1ply` against `td-expert-80-1ply` on seed 99, each decision with a choice ranked by `td-expert-deep-1ply` (`backend/ai/scripts/example_bank.py`, 10 minutes). Closeness is the number of checkers by which two positions' counts differ, both sides'; one example of each position and roll is kept.
- **The agent** (`backend/ai/src/backgammon_ai/llm/agent.py`) sees two protocols of `backgammon_ai.advice` and no network, so its package still imports no numpy. Under `explain`, the engine's first play is played whatever the model answers, and when the call fails.

## The experiment

Cubeless money games in duplicate pairs against `td-expert-deep-1ply`, the owner's choice of the expert network, from seed 20261228; the advisor is the same network unless said, so a model that always follows it plays the mirror match, and its points a game measure only what its own choices add or cost. Haiku alone played the same dice, for a paired comparison.

| Stage | Model | Strategy | Games | Spent, $ |
|---|---|---|---|---|
| e1 | Haiku | `advice`, TD Expert Deep 1-ply | 60 | 0.147 |
| e2 | Haiku | `advice`, the champion 1-ply | 60 | 0.154 |
| e3 | Haiku | `advice`, TD Expert 80 0-ply | 60 | 0.134 |
| e4 | Haiku | none | 60 | 0.730 |
| e5 | Sonnet | `advice` | 32 | 1.276 |
| e6 | Opus | `advice` | 20 | 1.703 |
| x1 | Haiku | `examples` | 60 | 0.752 |
| x2 | Sonnet | `examples` | 24 | 2.388 |
| x3 | Opus | `examples` | 16 | 5.426 |
| t1 | Haiku | `explain` | 4 | 0.012 |
| t2 | Opus | `explain` | 4 | 0.372 |

Every game was recorded (8,559 calls in all, no fallback), for **13.09 dollars** (13.10 with a two-game smoke test), on 2026-12-28, within the owner's 100-dollar day. The models are `claude-haiku-5-5`, `claude-sonnet-5-5` and `claude-opus-5-5` at medium effort.

## Results

### Points a game against TD Expert Deep at 1 ply

| Condition | Haiku | Sonnet | Opus |
|---|---|---|---|
| Alone | -1.48 (-1.86 to -1.10), 8 of 60 won | -1.75 against `td-1ply` (BG-83) | -0.79 against `td-1ply` (BG-83) |
| `advice`, TD Expert Deep 1-ply | +0.00 (-0.09 to +0.09), 30 of 60 | +0.06 (-0.06 to +0.19), 17 of 32 | +0.05 (-0.32 to +0.42), 10 of 20 |
| `advice`, the champion 1-ply | -0.18 (-0.53 to +0.16) | | |
| `advice`, TD Expert 80 0-ply | -0.22 (-0.57 to +0.13) | | |
| `examples` | -1.47 (-1.77 to -1.16), 8 of 60 | -1.79 (-2.10 to -1.49), 0 of 24 | -0.81 (-1.30 to -0.33), 4 of 16 |
| `explain` (the engine plays) | -0.50 (-1.48 to +0.48), 4 games | | +0.00, 4 games |

Over the same dice, Haiku with the advice against Haiku alone: **+1.48 points a game** (+1.09 to +1.87, 30 pairs); with the examples: +0.02 (-0.47 to +0.51). The earlier conditions played `td-1ply`, which is level with TD Expert Deep at 1 ply (the tournament above).

### How often the models followed the engine

Each model decision replayed and ranked again by the stage's advisor, or by TD Expert Deep at 1 ply for the stages without one (`analysis.json`):

| Stage | Decisions | The engine's first play | Mean rank of the play made | Overrides | Their cost by the engine's measure, mp a decision |
|---|---|---|---|---|---|
| Haiku alone | 1,345 | 39.3% | 4.69 | 816 | 66.8 |
| Haiku, `examples` | 1,355 | 43.8% | 4.14 | 762 | 66.5 |
| Sonnet, `examples` | 550 | 36.6% | 6.38 | 349 | 83.4 |
| Opus, `examples` | 316 | 53.8% | 2.90 | 146 | 38.0 |
| Haiku, `advice` (TD Expert Deep) | 1,270 | 99.1% | 1.06 | 12 | 0.04 |
| Haiku, `advice` (the champion) | 1,296 | 99.2% | 1.05 | 11 | 0.10 |
| Haiku, `advice` (TD Expert 80, 0-ply) | 1,186 | 99.7% | 1.01 | 4 | 0.04 |
| Sonnet, `advice` | 659 | 99.5% | 1.01 | 3 | 0.00 |
| Opus, `advice` | 395 | 98.0% | 1.05 | 8 | 0.07 |
| Haiku and Opus, `explain` | 187 | 100% | 1.00 | 0 | 0 |

Opus overruled the engine most often, eight times in 395 decisions, each by a few thousandths of a point (3.4 on average) by the engine's measure; the judge, another network, sees no loss from it either (below).

### Equity lost per play, the judge's view

BG-83's judge, the champion searched one ply, valued every play of every condition (the earlier ones against `td-1ply` included), in thousandths of a point (mp). An engine judged by another network shows their disagreement, not its errors: the champion loses 0.2 mp by its own measure, TD Expert Deep 6.2 by the champion's.

| Bot | Plays judged | Equity lost per play, mp | 95% interval |
|---|---|---|---|
| Haiku, `advice` (the champion) | 1,296 | 0.1 | 0.0 to 0.3 |
| `td-1ply`, the champion, as an opponent | 17,382 | 0.2 | 0.2 to 0.3 |
| Haiku, `advice` (TD Expert Deep) | 1,270 | 5.7 | 4.3 to 7.1 |
| Opus, `advice` | 395 | 5.8 | 3.6 to 8.0 |
| Sonnet, `advice` | 659 | 6.1 | 4.3 to 7.8 |
| `td-expert-deep-1ply`, as an opponent | 8,941 | 6.2 | 5.5 to 6.9 |
| Opus, `explain` | 80 | 6.2 | 0.0 to 13.4 |
| Haiku, `explain` | 107 | 9.1 | 3.4 to 14.7 |
| Haiku, `advice` (TD Expert 80, 0-ply) | 1,186 | 9.3 | 7.8 to 10.8 |
| Opus, `examples` | 316 | 45.3 | 27.7 to 62.8 |
| Opus, notes (BG-86) | 712 | 53.8 | 42.6 to 65.0 |
| Opus, the book (BG-90) | 666 | 59.0 | 41.3 to 76.7 |
| Opus alone | 731 | 65.2 | 49.4 to 81.0 |
| Opus, notes from free articles | 679 | 65.5 | 47.5 to 83.6 |
| Haiku, notes (BG-86) | 2,173 | 65.7 | 59.2 to 72.1 |
| Haiku alone (both opponents) | 3,570 | 70.9 | 65.3 to 76.4 |
| Haiku, `examples` | 1,355 | 72.6 | 62.7 to 82.4 |
| Sonnet, notes (BG-86) | 1,262 | 74.1 | 64.3 to 83.8 |
| Sonnet alone | 1,367 | 83.1 | 72.7 to 93.5 |
| Sonnet, `examples` | 550 | 94.5 | 75.0 to 114.1 |

The models' blunders (plays that give away more than 0.08) fall from 18% to 36% of their plays alone, with knowledge or with examples, to 0% to 3% with the advice (1% with TD Expert Deep's).

### Cost and latency

| Bot | Output tokens a call | Seconds a call (median) | Dollars a game |
|---|---|---|---|
| Haiku alone | 972 | 5.4 | 0.0121 |
| Haiku, `advice` | 76 | 1.0 | 0.0025 |
| Haiku, `explain` | 72 | 1.0 | 0.0030 |
| Sonnet alone | 418 | 4.9 | 0.1552 |
| Sonnet, `advice` | 51 | 1.2 | 0.0399 |
| Opus alone | 789 | 11.7 | 0.4744 |
| Opus, `advice` | 77 | 1.9 | 0.0851 |
| Opus, `explain` | 96 | 2.1 | 0.0929 |
| Opus, `examples` | 665 | 9.6 | 0.3391 |
| The engine alone (1 ply) | none | 0.015 to 0.06 | 0 |

A model with the engine's analysis has little left to think about: it writes about a tenth of the tokens, answers four to six times sooner, and costs a quarter to a fifth as much.

### The explanations

Opus, explaining TD Expert Deep's plays in one game (`t2-opus-explain`, game 0):

- **13/7 7/4\***: "Hitting on the 4-point puts a checker on the bar and gains tempo, with more gammon chances than running a back checker to the 15-point."
- **13/7 8/7** (6-1): "Making the 7-point with 13/7 8/7 builds a strong block against the checker on our 1-point; it beats running a back checker, keeping about 50% wins."
- **21/16 16/14**: "Running one back checker from the 21-point toward safety starts its escape before it gets trapped; stacking the midpoint instead leaves three back checkers stuck."
- **16/13 15/12 13/10 12/9**: "A pure race now, and we trail by twenty. Moving both back checkers to 10 and 9 sets up efficient bear-offs; about 20% to win."

Haiku's are as fluent and looser: "Running the back checkers from 21 and 17 to build toward your midpoint while bringing two checkers down from 13 to 9, a solid move that keeps your position flexible and strong." The clip of the game (`make clip ... NAME=td-explained`, below) shows Opus's lines as captions under the engine's plays.

## What the numbers say

- **Give the decision to the tool that is best at it.** A network of 38,021 weights, trained by self-play on a laptop, decides better than any Claude model given any knowledge (notes, a book, articles, solved examples), at no cost a move. Knowledge moved the models' error by a few thousandths at most; the engine's analysis removed nine tenths of it.
- **A model with the right tool trusts it, and costs less.** The models followed the analysis 98% to 99.7% of the time, and their overrides were too few and too small to matter, for better or worse. The agentic layer on top of the tool did not improve the decision; it cost a quarter to a fifth of what the model costs alone.
- **The tool's quality is the ceiling.** The models played at their advisor's level, whichever it was: a weaker engine gave weaker play.
- **What the model adds is language.** The engine gives numbers; the model turns them into a reason a person can follow, for a fraction of a cent. That is the role this experiment found for it: the interface between the engine and the person, not the one who decides.

## Caveats

- **One judge.** The champion at 1 ply judges every play; its own plays score 0.2 mp and another network's 6.2. The conditions are compared with each other and with the engine alone under the same judge.
- **Few games for the stronger models.** Sonnet's and Opus's points a game rest on 16 to 32 games; the judge's equity lost, over 300 to 1,300 plays a stage, is the sensitive measure. The earlier conditions played `td-1ply` on another seed.
- **The analysis mixes two depths.** The equities are the 1-ply search's, the chances the network's on the position after the play (0-ply); they can rank two plays differently, as gammons can.
- **Not exact mirrors.** The advisor searches every play; the opponent's bot searches the top eight of its 0-ply view. The `advice` and `explain` games are therefore close to the mirror match, not identical to it.
- **The explanations are not checked.** They were read, not graded by an expert. Some are loose or wrong in detail, and a fluent explanation can rationalise a play for reasons the engine never weighed: an explanation should be grounded in computed facts (the shots a play leaves, the points it makes) before a person relies on it.
- **The prompt says the engine is strong.** A model told that a tool plays at expert level is invited to follow it; that is how such a tool would be deployed, and it is part of what was measured.

## Reproducing it

```bash
# The tournament of the networks (52 minutes on ten processes)
uv run backgammon-arena roundrobin td-0ply td-1ply td-raw-160-0ply td-raw-160-1ply \
    td-expert-80-0ply td-expert-80-1ply td-expert-160-0ply td-expert-160-1ply \
    td-expert-deep-0ply td-expert-deep-1ply --money --duplicate --games 2000 \
    --seed 20261228 --workers 10 --json td-tournament.json

# The bank of solved positions (a minute of games, ten minutes of ranking)
uv run backgammon-arena roundrobin td-expert-deep-1ply td-expert-80-1ply --money \
    --duplicate --games 240 --seed 99 --workers 4 --record runs/bank-games
uv run python backend/ai/scripts/example_bank.py runs/bank-games \
    --advisor td-expert-deep-1ply --out td-expert-deep-bank.jsonl.gz

# A stage (the others change the model, the games, the strategy and its source)
uv run backgammon-arena roundrobin claude-haiku-5-5 td-expert-deep-1ply --money \
    --duplicate --games 60 --seed 20261228 --workers 12 --env-file .env \
    --record runs/e1-haiku-advice-deep --max-spend-usd 5 \
    --strategy advice --advisor td-expert-deep-1ply

# The report, with the judge
uv run backgammon-arena llm-report .knowledge/03-ai/extras/llm-engine-2026-12/records \
    --judgments judgements.jsonl.gz --results results.json

# The clip: the engine plays, Opus explains
make clip RECORD=.knowledge/03-ai/extras/llm-engine-2026-12/records/t2-opus-explain/claude-opus-5-5-vs-td-expert-deep-1ply-001.jsonl.gz \
    GAME=0 MOVES=25-36 NAME=td-explained HOOK="TD-Gammon picks every move. Claude explains why."
```

## What is committed

`.knowledge/03-ai/extras/llm-engine-2026-12/` holds the records of the eleven stages (`records/`), the bank (`td-expert-deep-bank.jsonl.gz`, 224 KB), the tournament's report and its gzipped log (`td-tournament/`), the report over every condition (`report.md`, `results.json`) and the follow analysis (`analysis.json`). The records hold the dice, the plays, each call's model, tokens, cost and comment, and the advisor's or the bank's name and hash; no prompt and no key. The clips stay in the git-ignored `frontend/clips/`. The rows of the notes written from free expert articles (the owner's test before this ticket, `rag:free-articles-notes`) come from records kept on the owner's machine with those notes, under the git-ignored `documents/derived/`; the judge's table holds their figures only.
