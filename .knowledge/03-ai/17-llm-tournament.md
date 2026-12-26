# LLM Tournament

Which models play backgammon better: the Claude models, the GPT models or the TD-Gammon network? BG-83 played a recorded tournament of single money games, 472 games with a Claude model on one side, and compared the players by their results, their cost and the quality of each play they made. **The answer is not close: the TD-Gammon network beats every Claude model, and so does PubEval, the 1992 linear evaluator, except that the two dearest models, Opus and Fable, cannot be separated from it.** Among the Claude models, Opus 5.5 plays best of the three that were played at length, then Haiku 5.5, then Sonnet 5.5; Fable 5.2, played in a small sample, is not distinguishable from Opus. The GPT models are not in the tournament: OpenAI's account has no credit left (see the GPT section below).

This page gives the method, the field and what it cost, the tables, what they say and how sure we are, three annotated plays, the caveats, and the commands to make the report again or to add games. The games, the logs and the figures are committed in `.knowledge/03-ai/extras/llm-tournament-2026-12/`. Whether strategy notes read through retrieval help the models close the gap is the next question, tested in [LLM Strategy](18-llm-strategy.md). The bots and the recording are in [LLM Players](16-llm-players.md); the arena, in [Arena](04-arena.md); the ratings, in [Ratings](15-ratings.md); the TD bots, in [TD Champion](12-td-champion.md).

## Method

- **The game.** Single money games without the cube, which the arena plays by default: gammons count 2 and backgammons 3, nobody can double or resign, so a game is played out. The prompt tells a model it is in "a money game, without the Jacoby rule", where gammons count: the game the judge below values. A 1-point match, which would have given a rateable log at once, tells a model that gammons do not count (`Game: match to 1 point`), so models and judge would not have been playing the same game (spec Q001).
- **Duplicate dice.** Games are played in pairs with the same dice and the colours swapped, which cancels the luck of the rolls for as long as the two games stay alike. Models do not repeat from a seed, so the dice and the schedule are reproducible, the plays are not. One run seed, 20261225, for every stage; each pair has its own derived seed.
- **Effort.** Every Claude model asked at the default difficulty, `medium`. Each stage played up to 12 games at once, on threads (`roundrobin --money`, new in BG-83).
- **The judge.** The recorded steps hold the engine's commands, so the report replays every game with the engine and rebuilds each decision's position. For each decision in which a player had a choice (more than one legal play), the TD champion (`td-1ply`'s network) values every legal play, searched 1 ply, as the cubeless equity in points per game. The play made is charged with **the equity it gave away**: the value of the best play less its own, never negative, in millipoints (mp, a thousandth of a point) as GNU Backgammon reports it. A **blunder** is a play that gives away more than 0.08. A play is **equal to the judge's** when it is worth the best play's value. A decision the heuristic fallback played, because the model could not answer, is counted but not judged: the model did not choose it.
- **Intervals.** Points per game have a 95% interval over the independent units, which are the pairs of games that duplicate dice make. A win rate has a Wilson interval. The mean equity lost has an interval over games, since the decisions of one game are not independent: the mean is a ratio, and its variance is that of the games' residuals around it.
- **Prices.** `llm/pricing.py`, read on 2026-12-25 (USD per million tokens, input and output): Haiku 5.5 0.10 and 0.50, Sonnet 5.5 2.00 and 10.00, Opus 5.5 4.00 and 20.00, Fable 5.2 8.00 and 40.00; cache writes and reads at their own prices.

## The field and what it cost

| Stage | Players | Games | LLM calls | Cost, $ | Playing time |
|---|---|---:|---:|---:|---:|
| `s0` | Haiku v `random`, Sonnet v `random`, Opus v `random` (sanity, and the first costs) | 12 | 342 | 2.43 | 22 min |
| `b1` | Haiku v `td-1ply` | 100 | 2,225 | 1.21 | 24 min |
| `b2` | Haiku v `pubeval` | 100 | 2,475 | 1.29 | 26 min |
| `b3` | Haiku v `td-0ply` | 40 | 946 | 0.52 | 12 min |
| `b4` | Sonnet v `td-1ply` | 48 | 1,368 | 7.45 | 19 min |
| `b5` | Sonnet v `pubeval` | 48 | 1,556 | 7.76 | 20 min |
| `h1` | Haiku v Sonnet | 20 | 1,339 | 3.90 | 17 min |
| `b6` | Opus v `td-1ply` | 28 | 731 | 13.28 | 23 min |
| `b7` | Opus v `pubeval` | 28 | 672 | 11.94 | 19 min |
| `h2` | Haiku v Opus | 12 | 683 | 6.04 | 24 min |
| `h3` | Sonnet v Opus | 12 | 708 | 8.35 | 23 min |
| `f1` | Fable v `td-1ply` | 12 | 321 | 11.06 | 24 min |
| `f2` | Fable v `pubeval` | 12 | 321 | 9.33 | 15 min |
| `p1` | `td-1ply`, `td-0ply`, `pubeval`, `random`, every pair (no model) | 600 | 0 | 0 | 2 min |
| | **Total** | **1,072** | **13,687** | **84.56** | **4.5 hours** |

The tournament cost **84.56 dollars** of the 90 the owner set (the daily ledger, which also holds 0.01 dollars BG-82 spent, reads 84.57), in 4.5 hours of play spread over about 5.7 hours, since the stages ran one after another. Sizes follow the cost measured in `s0` (per side of a game: Haiku 0.013 dollars, Sonnet 0.16, Opus 0.47, Fable 0.85, against BG-82's estimates of 0.013, 0.25, 0.5 and 1): many games for the cheap models, few for the dear ones, each model against the strong benchmark `td-1ply` and the baseline `pubeval`, the models against each other with fewer games, and `random` as a sanity check. `td-0ply` met only Haiku, to place the second TD bot; `p1` plays the benchmarks against each other, for references. The records hold 1,072 games in 21 files of at most 251 KB.

## Results

The tables are those of `backgammon-arena llm-report` (the commands are at the end). A bot's points per game are the points it won less those it lost, a single game counting 1, a gammon 2 and a backgammon 3.

### Against the benchmarks

Models faced different opponents in different numbers, so pooled points per game across all opponents cannot be compared. Against the same two opponents they can, and the last column does it:

| Model | v `td-1ply` | v `td-0ply` | v `pubeval` | v `random` | Pooled v `td-1ply` and `pubeval` |
|---|---:|---:|---:|---:|---:|
| `claude-opus-5-5` | -0.79 (-1.39 to -0.18), 28 games |  | -0.36 (-0.90 to +0.19), 28 games | +3.00 (+3.00 to +3.00), 4 games | **-0.57** (-0.98 to -0.16), 56 games |
| `claude-fable-5-2` | -1.00 (-1.76 to -0.24), 12 games |  | -0.33 (-0.99 to +0.32), 12 games |  | **-0.67** (-1.18 to -0.15), 24 games |
| `claude-haiku-5-5` | -1.25 (-1.47 to -1.03), 100 games | -1.55 (-1.91 to -1.19), 40 games | -1.10 (-1.35 to -0.85), 100 games | +2.25 (+1.76 to +2.74), 4 games | **-1.18** (-1.34 to -1.01), 200 games |
| `claude-sonnet-5-5` | -1.75 (-2.02 to -1.48), 48 games |  | -1.23 (-1.60 to -0.86), 48 games | +2.75 (+2.26 to +3.24), 4 games | **-1.49** (-1.73 to -1.25), 96 games |

### Head to head

Every pair that played, from the first-named bot's side (points per game, 95% interval):

| Pair | Games | First won | First's points per game | 95% interval |
|---|---:|---:|---:|---:|
| `claude-haiku-5-5` v `claude-sonnet-5-5` | 20 | 14-6 | +0.70 | -0.14 to +1.54 |
| `claude-haiku-5-5` v `claude-opus-5-5` | 12 | 5-7 | +0.17 | -0.73 to +1.07 |
| `claude-sonnet-5-5` v `claude-opus-5-5` | 12 | 5-7 | +0.08 | -1.19 to +1.36 |
| `td-1ply` v `td-0ply` | 100 | 49-51 | -0.03 | -0.26 to +0.20 |
| `td-1ply` v `pubeval` | 100 | 72-28 | +0.63 | +0.41 to +0.85 |
| `td-0ply` v `pubeval` | 100 | 64-36 | +0.44 | +0.18 to +0.70 |
| `td-1ply` v `random` | 100 | 100-0 | +2.78 | +2.70 to +2.86 |
| `td-0ply` v `random` | 100 | 100-0 | +2.55 | +2.43 to +2.67 |
| `pubeval` v `random` | 100 | 99-1 | +2.48 | +2.33 to +2.63 |

The models' games against the benchmarks are in the table above; the other rows are `p1`, the references.

### FIBS ratings

`backgammon-arena ratings` on the tournament's log (each complete game a 1-point match, in the order of the files; `ratings.json` here, never `models/ratings.json`):

| # | Bot | Rating | Matches won |
|---|---|---:|---:|
| 1 | `td-1ply` | 2370 | 383 of 488 (78.5%) |
| 2 | `td-0ply` | 2253 | 251 of 340 (73.8%) |
| 3 | `pubeval` | 1922 | 303 of 488 (62.1%) |
| 4 | `claude-fable-5-2` | 1466 | 7 of 24 (29.2%) |
| 5 | `claude-opus-5-5` | 1456 | 36 of 84 (42.9%) |
| 6 | `claude-sonnet-5-5` | 1106 | 30 of 132 (22.7%) |
| 7 | `claude-haiku-5-5` | 889 | 61 of 276 (22.1%) |
| 8 | `random` | 559 | 1 of 312 (0.3%) |

Ratings are relative and the order of the games is part of them. Fable and Opus have so few games that their ratings have hardly left the 1500 everyone starts at (the newcomer ramp), so their order says nothing: the points per game carry the comparison, and carry gammons, which a rating leaves out.

### Cost and latency

| Model | Calls per game | Output tokens per call | Fallbacks | Total, $ | Per game, $ | Per game won, $ | Mean s | Median s | 90th pct s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `claude-haiku-5-5` | 24.5 | 957 | 0 (0%) | 3.607 | 0.0131 | 0.0591 | 5.6 | 5.3 | 8.4 |
| `claude-sonnet-5-5` | 31.0 | 404 | 4 (0%) | 21.254 | 0.1610 | 0.7085 | 4.6 | 4.7 | 8.7 |
| `claude-opus-5-5` | 26.1 | 784 | 0 (0%) | 39.307 | 0.4679 | 1.0919 | 12.2 | 11.4 | 18.8 |
| `claude-fable-5-2` | 26.8 | 693 | 0 (0%) | 20.393 | 0.8497 | 2.9133 | 12.2 | 11.7 | 19.4 |

A game is about 25 calls for a side, one for each decision with a choice; the other plays are forced. The cost is per side: a game between two models costs both. Output tokens include the model's thinking.

### Move quality

The judge's view of every play with a choice (24,807 in all): the mean equity given away, its 95% interval over games, the blunders, the plays equal to the judge's, the plays that hit a blot beside the judge's own best plays that hit, and the fallbacks.

| Bot | Plays judged | Equity lost per play, mp | 95% interval, mp | Blunders (over 0.08) | Equal to the judge's | Plays that hit (judge's) | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|---:|
| `td-1ply` | 4639 | 0.3 | 0.2 to 0.4 | 0% | 99% | 25% (26%) | 0 (0%) |
| `td-0ply` | 988 | 7.6 | 5.8 to 9.5 | 2% | 76% | 23% (24%) | 0 (0%) |
| `pubeval` | 5189 | 27.0 | 25.0 to 29.1 | 11% | 61% | 26% (26%) | 0 (0%) |
| `claude-fable-5-2` | 642 | 47.4 | 32.3 to 62.5 | 19% | 49% | 22% (19%) | 0 (0%) |
| `claude-opus-5-5` | 2192 | 60.7 | 51.4 to 70.1 | 23% | 48% | 28% (20%) | 0 (0%) |
| `claude-haiku-5-5` | 6760 | 69.2 | 65.1 to 73.2 | 27% | 43% | 24% (21%) | 0 (0%) |
| `claude-sonnet-5-5` | 4089 | 82.6 | 75.4 to 89.9 | 31% | 39% | 33% (24%) | 4 (0%) |
| `random` | 308 | 164.4 | 144.3 to 184.5 | 61% | 9% | 10% (26%) | 0 (0%) |

`td-1ply` against its own judgement is near zero by construction, not exactly zero: the judge is the same network at the same depth, and the only difference is that the bot's search keeps the eight best plays by their 0-ply value while the judge values all of them (0.3 mp). The TD bots and `pubeval` are measured on their decisions in these games, against models. `random` played the sanity games and the references' pairs.

### A spot check at 2 plies

The judge searches 1 ply; a deeper search sees more, so one decision in a hundred (246 decisions, chosen by a checksum of their names and so the same at both depths) was judged at 2 plies too, with a filter of 4 plays below the root (about ten seconds a decision on this machine, which is why it is a sample). The equity given away per play on those decisions:

| Bot | Plays | At 1 ply, mp | At 2 plies, mp |
|---|---:|---:|---:|
| `td-1ply` | 46 | 0.7 | 3.3 |
| `td-0ply` | 6 | 11.0 | 5.9 |
| `pubeval` | 52 | 34.5 | 42.4 |
| `claude-opus-5-5` | 19 | 69.6 | 79.1 |
| `claude-haiku-5-5` | 74 | 77.4 | 82.0 |
| `claude-sonnet-5-5` | 41 | 83.6 | 84.9 |
| `claude-fable-5-2` | 5 | 112.0 | 89.6 |

The picture does not change: the two TD bots and PubEval give away a fraction of what the models do, and the models are close together, a little higher at 2 plies for most. The judges choose a different best play in about one decision in five (`td-1ply`, which plays the 1-ply best, matches the 2-ply judge's best play 80% of the time and loses only 3.3 mp by its measure), which says the disagreements are between nearly equal plays. The models' own order is not tested by this sample: it has 5 to 74 plays for each (intervals in `report-2ply-sample.md` are 40 mp or more wide), and it is there to show that the judge's depth is not what produces the gap between the models and the bots.


## What the numbers say

1. **The TD-Gammon network is far ahead of every Claude model. Certain.** `td-1ply` beats Haiku 86 games to 14, Sonnet 45 to 3, Opus 22 to 6 and Fable 9 to 3, and every interval of points per game is entirely below zero (Opus's, the closest, is -1.39 to -0.18). `td-0ply` beats Haiku 36 to 4. The two TD bots are level with each other in money play (49-51 in 100 games, -0.03 points per game).
2. **A 1992 evaluator also beats the cheap models. Certain for Haiku and Sonnet, not for the dear ones.** `pubeval` beats Haiku 80 to 20 and Sonnet 36 to 12, with intervals entirely below zero. Opus (-0.36, 28 games) and Fable (-0.33, 12 games) have intervals that include zero: they may be level with it, probably a little below.
3. **Among the Claude models: Opus, then Haiku, then Sonnet.** Against the same two opponents (the pooled column): Opus -0.57, Haiku -1.18, Sonnet -1.49; Opus's interval (-0.98 to -0.16) lies above Haiku's (-1.34 to -1.01) by a hair and well above Sonnet's (-1.73 to -1.25). The equity given away per play agrees: Opus 61 mp, Haiku 69, Sonnet 83, and Sonnet's interval (75 to 90) lies above Haiku's (65 to 73). *Opus over Sonnet: confident. Haiku over Sonnet: fairly confident, on the quality of the plays more than on the results. Opus over Haiku: less so, the intervals nearly touch.* The head-to-head games cannot settle it: Haiku beat Sonnet 14-6, and Opus took 7-5 against both, with intervals that include zero.
4. **Fable 5.2 is not shown to be better than Opus 5.5.** Its 24 games give -0.67 against Opus's -0.57, and its plays lose 47 mp against 61, with intervals (32 to 62 and 51 to 70) that overlap. It is the dearest by far (0.85 dollars a game, 1.8 times Opus), so the sample says only that it is not obviously worth it.
5. **The models give away far more than the bots, mostly by hitting.** A Claude play gives away 47 to 83 mp, against 27 for PubEval, 8 for `td-0ply` and 164 for a random player, and 23% to 31% of their plays are blunders, against 11% for PubEval. At about 25 decisions a game, Haiku gives away about 1.7 points a game, Opus 1.6, Fable 1.3, Sonnet 2.6, PubEval 0.7. The largest mistakes are hits: of the 233 plays that gave away more than half a point, 55% hit a blot, against 27% of all the models' plays, and in 31% the judge's best play does not hit at all. Sonnet and Opus hit in 33% and 28% of their plays where the judge's choice hits in 24% and 20%; the bots match the judge within a point. Their comments celebrate the hit ("Double hit!").
6. **Cost does not buy strength at the same rate.** Haiku costs 0.013 dollars a game, a thirty-sixth of Opus, and its plays give away 14% more equity (69 mp against 61); per game won it costs 0.06 dollars where Opus costs 1.09. Sonnet, in between at 0.16, was the weakest.
7. **Sonnet thinks the least, and is the fastest and the weakest.** At the same `medium` effort, Sonnet wrote 404 output tokens a call (thinking included), Haiku 957, Opus 784, Fable 693. Sonnet's call takes 4.6 s against Haiku's 5.6 s and Opus's 12.2 s. Whether more thinking would make Sonnet play better is a hypothesis this run did not test: the effort setting means something different for each model.
8. **Fallbacks are negligible.** 4 of 13,687 calls fell back to the heuristic bot, all Sonnet's: three answers named a play that was not listed, and one ran over the output cap of 8,000 tokens. The other models made none.

## Three plays

Each is the model's own comment beside what the judge found. Notation is the mover's: `13/7` moves a checker from its 13-point to its 7-point, `*` is a hit.

- **A good play, Opus 5.5 against `random`** (`s0-calibration/claude-opus-5-5-vs-random#0`, step 20): it played `20/18* 6/5`, the judge's best play (equal to it: 0 mp lost, 29 legal plays, the position worth +1.06). It said: "Hitting on your side and making my 5-point; two of yours on the bar now." The comment names the two things the play does, and both are right.
- **A typical mistake, Haiku 5.5 against `td-1ply`** (`b1-haiku-td1/claude-haiku-5-5-vs-td-1ply#0`, step 25): it played `13/7 8/7`, the judge preferred `8/2 6/5`; 130 mp lost, among 16 legal plays. It said: "Making the 7-point with a builder from 8 gives a stronger block; I'm leaving a midpoint blot, so good luck with the 1s." The model weighs the block against the blot it leaves and says so, and reaches the wrong balance: a play that is not an error of rules or of reading, but of judgement, which is most of what the 69 mp are.
- **A blunder, Opus 5.5 against Haiku 5.5** (`h2-haiku-opus/claude-haiku-5-5-vs-claude-opus-5-5#2`, step 40): with 6-1, it played `8/2* 5/4*`, the judge preferred `24/23 23/17*`; 1,207 mp lost, the largest of Opus's. It said: "Double hit! Two of yours go to the bar while I try to close you out." Its two back checkers were behind a five-point prime; the 6-1 let one jump out and hit (the best play is worth +0.06), and the double hit in its home board left it trapped (-1.15). The comment sees the two checkers on the bar and not the prime. The same pattern, a hit chosen over what the position needed, is behind 55% of the half-point mistakes.

## Caveats

- **Sample sizes.** Opus has 56 games against the benchmarks and Fable 24, the head-to-head pairs 12 to 20: their intervals are wide and every head-to-head interval includes zero. The quality of plays has far more data (hundreds to thousands of decisions a model), which is why the findings lean on it; Fable's 642 plays are the fewest.
- **Cubeless play only.** The tournament says nothing of the doubling cube, of resigning, or of match play: the models are not asked for them (ADR-014), and a few 3-point matches with the cube, which the plan allowed for flavour, were left out to spend the budget on money games.
- **One judge.** The judge is the 1-ply TD champion: strong (+0.387 points a game against PubEval), cubeless, and the same family as the two TD bots, so it favours their style. A play it dislikes may be fine, and its equities are estimates, not rollouts. The 2-ply check above is a spot check on a sample, not a second judge.
- **The models' randomness.** The same model on the same position can play differently, and a model cannot be replayed from a seed: the dice, the schedule and the record can, the plays cannot. Duplicate dice cancel the luck of the rolls only until the two games of a pair diverge.
- **One setting.** One prompt, one effort (`medium`), one run: the tournament compares the models as the arena asks them, not at their best. Effort scales per model, which is why Sonnet thinks the least.
- **Ratings** are of 1-point matches in file order, with the newcomer ramp: only the order of the well-sampled bots (the TD bots, `pubeval`, Haiku, Sonnet, `random`) means anything.
- **Prices** are those of 2026-12-25, and models change under their names; the records name the model that answered each call.
- **A cosmetic fault of BG-82's threads.** At the end of a unit the HTTP client of a bot is closed after its event loop; Python prints `Task exception was never retrieved ... Event loop is closed` (14 times in `b2`, once in `b7`). No game was affected; the logs here leave those tracebacks out. It is one for a later ticket.

## GPT

The GPT models are **pending the owner adding OpenAI credit**. The check that the plan asked for ran first: one recorded game of `gpt-6-luna` against `random` under a 0.5 dollar cap; every one of its 19 calls was answered `429 credit_balance_exhausted` and the heuristic bot played the game as the fallback, so no GPT game is in the tournament (the request itself, with its strict schema, is not yet confirmed against a real model). The commands to add them are ready at the end of this page: once credit is added, they play `gpt-6-luna` (the small model, priced as Haiku: 0.10 and 0.50 dollars per million tokens) and `gpt-6-3-astra` (the flagship, priced as Fable: 8.00 and 40.00) against the same benchmarks, into folders of their own, and the reports are made again over all the records. Only about 5 of this run's 90 dollars are left, so they need a new day's cap: a game of `gpt-6-luna` should cost about what Haiku's does (0.013 dollars), and one of `gpt-6-3-astra` about what Fable's does (0.85), which makes the flagship's 48 games about 40 dollars.

## Reproducing and extending it

Every command reads the keys with `--env-file .env` and never shows them. The games run one arena process at a time, as the ledger is not locked across processes. `--max-spend-usd` counts the day's other runs and the guard stops a run before it passes it; the ledger counts by UTC day, and this run crossed midnight UTC, so its last stages took a cap computed from the whole run's spend to stay under 90 dollars:

```bash
EX=.knowledge/03-ai/extras/llm-tournament-2026-12
SEED=20261225
stage() {  # NAME GAMES BOT BOT
  uv run backgammon-arena roundrobin $3 $4 --money --duplicate --games $2 --seed $SEED --workers 12 \
    --env-file .env --record $EX/records/$1 --max-spend-usd 90 --json $EX/logs/$1.log.json \
    > $EX/logs/$1.txt 2> $EX/logs/$1.err
}
stage b1-haiku-td1 100 claude-haiku-5-5 td-1ply
stage b2-haiku-pubeval 100 claude-haiku-5-5 pubeval
stage b3-haiku-td0 40 claude-haiku-5-5 td-0ply
stage b4-sonnet-td1 48 claude-sonnet-5-5 td-1ply
stage b5-sonnet-pubeval 48 claude-sonnet-5-5 pubeval
stage h1-haiku-sonnet 20 claude-haiku-5-5 claude-sonnet-5-5
stage b6-opus-td1 28 claude-opus-5-5 td-1ply
stage b7-opus-pubeval 28 claude-opus-5-5 pubeval
stage h2-haiku-opus 12 claude-haiku-5-5 claude-opus-5-5
stage h3-sonnet-opus 12 claude-sonnet-5-5 claude-opus-5-5
stage f1-fable-td1 12 claude-fable-5-2 td-1ply
stage f2-fable-pubeval 12 claude-fable-5-2 pubeval
# the references: no model, no ledger
uv run backgammon-arena roundrobin td-1ply td-0ply pubeval random --money --duplicate --games 100 \
  --seed $SEED --workers 2 --record $EX/records/p1-policy-references
```

(`s0` is the same command with `--games 4` for each Claude model against `random`.) The report, from the records alone; `--judgments` keeps the judge's valuations between runs, so adding games searches only the new ones (without a cache, the 1-ply judge takes about twenty minutes for the 24,807 decisions, on one core):

```bash
R=$EX/records
# every game: results, head to head, costs; the log of 1-point matches for the ratings
uv run backgammon-arena llm-report $R --no-judge --results $EX/results-all.json \
  --ratings-log $EX/tournament-log.json > $EX/report-all.md
uv run backgammon-arena ratings $EX/tournament-log.json --pubeval-games 0 \
  --out $EX/ratings.json --date 2026-12-26 > $EX/ratings.txt
# the games of the models, judged by the champion at 1 ply
uv run backgammon-arena llm-report $R/s0-calibration $R/b* $R/h* $R/f* \
  --judgments judgements-1ply.jsonl.gz --results $EX/results-judged.json > $EX/report-judged.md
# the spot check: one decision in 100 at 2 plies (seconds a decision), and the same at 1 ply
uv run backgammon-arena llm-report $R/s0-calibration $R/b* $R/h* $R/f* --plies 1 --sample 100 \
  --judgments judgements-1ply.jsonl.gz --results $EX/results-1ply-sample.json > $EX/report-1ply-sample.md
uv run backgammon-arena llm-report $R/s0-calibration $R/b* $R/h* $R/f* --plies 2 --top-k 4 \
  --sample 100 --judgments judgements-2ply.jsonl.gz --results $EX/results-2ply-sample.json \
  > $EX/report-2ply-sample.md
```

To add the GPT models once OpenAI has credit, play them into folders of their own (with the `stage` function above) and make the reports again over `$EX/records`:

```bash
stage g1-luna-td1 100 gpt-6-luna td-1ply
stage g2-luna-pubeval 100 gpt-6-luna pubeval
stage g3-luna-haiku 20 gpt-6-luna claude-haiku-5-5
stage g4-astra-td1 24 gpt-6-3-astra td-1ply
stage g5-astra-pubeval 24 gpt-6-3-astra pubeval
```

The report counts a model as every bot that made a call, so a GPT bot joins the tables, the benchmark column (once it has met `td-1ply` and `pubeval` in 10 games or more) and the ratings by itself; a model that fell back on every call shows it in its fallback column. To rate a longer log, use a new `--out`: `ratings` rates a log once into a file.

## What is committed

`.knowledge/03-ai/extras/llm-tournament-2026-12/`:

- `records/`, one folder for each stage: the gzipped JSON Lines records (format in [LLM Players](16-llm-players.md)), each file under 400 KB;
- `logs/`: the report, the timing and the spend of each stage (`.txt`, `.err`) and its match log (`.log.json`);
- `report-all.md`, `results-all.json`, `tournament-log.json`, `ratings.json` and `ratings.txt`: every game, the log of 1-point matches and its FIBS ratings;
- `report-judged.md` and `results-judged.json`: the games of the models, judged;
- `report-1ply-sample.md`, `report-2ply-sample.md` and their `results-*-sample.json`: the spot check.
