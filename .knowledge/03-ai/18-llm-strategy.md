# LLM Strategy

Does strategy knowledge help the Claude models play backgammon better against TD-Gammon? BG-83 found the models far behind the network (between -0.79 and -1.75 points a game against `td-1ply`, each play giving away 47 to 83 millipoints), and found that 55% of their half-point mistakes were hits chosen over what the position needed. BG-86 gave the models strategy notes to read, through retrieval, and played a recorded experiment on the same dice as the tournament's baseline. **The answer: a little, in the right direction, and not proved for any one model.** The notes lowered the equity each play gave away in all four combinations that were tried (by 2 to 11 millipoints a play, from 65-83 to 54-74), cut blunders and cut the models' habit of hitting, and moved points per game up in all four; but no model's equity-lost interval excludes zero, and only one of the four points-per-game comparisons does (Sonnet's, which also had the worst baseline). **The models are as far behind TD-Gammon as before**: every one still loses to `td-1ply` with an interval entirely below zero (-0.61 to -1.23 points a game, against -0.79 to -1.75 without notes), and still gives away 54 to 74 millipoints a play against the network's 0.2. The experiment cost 25.02 dollars.

This page gives the question and the books, the corpus and the retriever, the design of the experiment, the results beside the baseline, what the numbers say, the caveats and the commands to reproduce it. The models and the recording are in [LLM Players](16-llm-players.md); the tournament this builds on, in [LLM Tournament](17-llm-tournament.md); the arena, in [Arena](04-arena.md). The records, the logs and the figures are committed in `.knowledge/03-ai/extras/llm-strategy-2026-12/`. BG-90 re-ran the `rag` stages with a real book as the corpus, kept on the owner's machine: [Book RAG](22-book-rag.md).

## The question and the books

The owner asked for good books on how to play and on strategy, to be used as retrieval, so that the models could be tested with them. The books are copyrighted, so none of their text was fetched, copied or quoted: the list below was checked on the public catalogue pages of bkgm.com (authors, publishers, years and the contents of each book), and the notes that the models read were written for this project, from widely known theory (next section).

| Book | Author | Year | What it teaches |
|---|---|---|---|
| *The Backgammon Book* | Oswald Jacoby and John R. Crawford | 1970 | The first modern all-round introduction: how to play, the opening, the cube, with history and etiquette. |
| *Backgammon* | Paul Magriel | 1976 | The classic ("the Bible"): the four game plans (running, holding, priming, attacking), the opening rolls, builders and flexibility, the golden point, priming and timing, holding games and back games, the pip count; thin on the cube and partly dated. |
| *Advanced Backgammon*, volumes 1 and 2 | Bill Robertie | 1991 | Positions grouped by concept for the improving player: priming, blitzing, anchors, back games, doubling. |
| *Backgammon for Winners* | Bill Robertie | 1993 | A beginner's guide: the rules, the aims of the opening, the opening rolls by kind (blocking, splitting the bar point, building, slotting) and two sample games. |
| *New Ideas in Backgammon* | Kit Woolsey and Hal Heinrich | 1996 | Hard positions in which strong players erred: where the usual rules of thumb fail. |
| *501 Essential Backgammon Problems* | Bill Robertie | 2000 | 501 problems in 31 chapters across the whole game, each with a short explanation: openings, blitzes, anchors, priming, holding and back games, races, the bear-off, the cube. |
| *Modern Backgammon* | Bill Robertie | 2001 | What the neural-network programs, TD-Gammon's heirs, taught about checker play: efficiency, connectivity, non-commitment and robustness. |
| *Classic Backgammon Revisited* | Jeremy Paul Bagai | 2001 | 120 problems that re-examine the advice of the classic books with the bots, correcting what no longer holds. |
| *The Backgammon Encyclopedia*, volume 1 | Kit Woolsey | 2002 | 210 reference positions of the doubling cube; the cube is outside this experiment, whose games are cubeless. |
| *Backgammon Boot Camp* | Walter Trice | 2004 | The modern systematic course: primes and closeouts, blitzing, anchors, the opening roll, when to hit, game plan, timing, duplication and diversification, races and the bear-off, backgames, the cube and match play. |

Two of them speak to this question directly: *Modern Backgammon* describes the style that neural networks such as TD-Gammon showed (flexible, connected, non-committal play), and *Backgammon Boot Camp* has a chapter on when to hit.

## The corpus and the retriever

**The corpus** is six Markdown files in `backend/ai/src/backgammon_ai/llm/strategy/`, 4,700 words in 63 sections of 30 to 120 words, each file saying at its top that it was written for this project from general theory and is taken from no one book: the opening play of each of the 15 non-double rolls and of the doubles, and how to answer an opening play; making points, the most valuable points, builders, slotting, splitting, building and escaping a prime, timing; when to hit and when not to (hitting loose in the home board, breaking a good point to hit, return shots with the table of shots by distance, the cost of a blot against a strong board, tempo hits, double hits, safe and bold plays); blitzes and closeouts, anchors, the holding game, the back game, escaping and prime against prime; the pip count, the race, the bear-off and bearing off safely against contact; and gammon chances, playing for them and saving them. Points are numbered from the side to play, as the prompt numbers them.

**The retriever** (`backgammon_ai.llm.strategy`) is plain Python: no model, no network, no new dependency. For a play request it:

1. **describes the position**: the phase (`opening`, `contact`, `race` or `bear-off`), both pip counts, each side's blots, made points and bar, the anchors and the checkers back, the home-board points and the longest prime of each side, whether one of the legal plays hits, and, in an opening move or a reply to one, the roll;
2. turns the description into keywords in the corpus's own vocabulary (the roll counts four times, so that an opening roll finds its own section; `hit`, `blot`, `anchor`, `prime`, `race`, `gammon`...);
3. scores every section with BM25 (Lucene's IDF, `k1` 1.5, `b` 0.75; a section's title counts twice) and returns the best three, ties broken by the corpus order. The same position always gets the same sections in the same order.

For example, the opening 6-1 gets "Opening 6-1", "Opening aims" and a third note; a pure race gets "The race" and "Racing efficiently"; a bear-off against a checker on the bar or an anchor gets "Bearing off safely against contact".

**The three modes.** An LLM agent (and the arena's `--strategy`) takes:

| Mode | What the prompt holds |
|---|---|
| `none` | Nothing added: the request is what it was before BG-86, byte for byte. The default everywhere; the server's Claude seats are unchanged. |
| `rag` | The system prompt gains a short paragraph saying that some messages carry "Strategy notes", picked by a keyword search, which are advice and may not fit; the user message carries the three best sections between the dice and the legal plays (the plays stay last). The notes add about 380 to 500 uncached input tokens a call, and the paragraph about 115 cached ones. |
| `primer` | The system prompt gains the whole corpus (about 8,600 tokens), cached with the rest: after the first call it is read from the cache (about 10,000 cached tokens a call, against 1,340). |

## The experiment

The design was written in the ticket's spec (`.knowledge/artifacts/tickets/BG-86/spec.md`) before any game was played.

- **Games.** Cubeless money games in duplicate pairs against `td-1ply`, seed 20261225 and effort `medium`, exactly as BG-83's `b1`, `b4` and `b6`. The pair seed depends on the run's seed and the two bots' names alone, and a strategy is an option of the run and changes no name, so the first *N* games have BG-83's dice, and a game pairs with the baseline game of the same index. Models do not repeat from a seed, so the dice repeat and the plays do not.
- **Stages.** Haiku 5.5 with `rag` (100 games) and with `primer` (100 games), Sonnet 5.5 with `rag` (48 games), Opus 5.5 with `rag` (28 games): the baseline's sizes. Fable 5.2 is left out as too dear, and so are GPT (no credit) and `primer` for the dear models.
- **Metrics**, each against the baseline's games of the same model:
  1. **Equity lost per play**, the sensitive measure: the judge is BG-83's (the TD champion at 1 ply valuing every legal play); the mean in millipoints (mp), its 95% interval over games, and the difference from the baseline with an interval from the two standard errors. "The knowledge narrows the gap" means a lower loss whose difference has an interval below zero.
  2. **Points per game** against `td-1ply`, paired by unit (a pair of games on the same dice): the mean of the unit differences with its 95% interval. The games diverge after a few plays, so the pairing removes little luck and the interval is wide.
  3. **Blunders**: plays that give away more than 0.08.
  4. **The hit bias**: the share of plays that hit, beside the judge's own share.
  5. **Cost and latency** per game and per call.
- **Spend.** The ledger held 47.62 dollars for 2026-12-26 when the ticket started; every stage passed `--max-spend-usd` (the day's ledger when it started plus its allowance), and the experiment's total was held under 60 dollars.

## Results

### What was played and what it cost

Prices as in BG-83 (`llm/pricing.py`, USD per million tokens, input and output: Haiku 5.5 0.10 and 0.50, Sonnet 5.5 2.00 and 10.00, Opus 5.5 4.00 and 20.00). The first four rows are the experiment; the smoke stage (4 games each of `rag` and `primer`, seed 1, Haiku) checked that the notes reach the prompt and that the records name the strategy, and is in no figure below.

| Stage | Model, strategy | Games | LLM calls | Cost, $ | Playing time |
|---|---|---:|---:|---:|---:|
| `r1-haiku-rag` | Haiku 5.5, `rag` | 100 | 2,173 | 1.28 | 22 min |
| `r2-haiku-primer` | Haiku 5.5, `primer` | 100 | 2,178 | 1.47 | 24 min |
| `r3-sonnet-rag` | Sonnet 5.5, `rag` | 48 | 1,264 | 8.19 | 12 min |
| `r4-opus-rag` | Opus 5.5, `rag` | 28 | 712 | 13.99 | 24 min |
| `s1` (smoke, seed 1) | Haiku 5.5, `rag` then `primer` | 4 and 4 | 155 | 0.10 | 8 min |
| | **Total** | **284** | **6,482** | **25.02** | **1.5 hours** |

The ledger for 2026-12-26 went from 47.62 to 72.64 dollars during it, under the 60 dollars the experiment was given and within the day's cap of 100. Every stage ran at the sizes of the design: nothing was shrunk, repeated or extended. The records are 4 files of at most 225 KB; no call fell back except 2 of Sonnet's 1,264.

### Points per game against `td-1ply`, with and without notes

Each row is the same model, the same opponent and the same dice (seed 20261225); the baseline is BG-83's `b1`, `b4` and `b6`. The paired difference is the mean over the units of the dice (a pair of games) of the points with notes less the baseline's points on the same dice.

| Model, strategy | Games | With notes (95% interval) | Baseline (95% interval) | Paired difference (95% interval), units |
|---|---:|---:|---:|---:|
| Haiku 5.5, `rag` | 100 | -1.18 (-1.39 to -0.97) | -1.25 (-1.47 to -1.03) | +0.07 (-0.23 to +0.37), 50 |
| Haiku 5.5, `primer` | 100 | -1.21 (-1.46 to -0.96) | -1.25 (-1.47 to -1.03) | +0.04 (-0.26 to +0.34), 50 |
| Sonnet 5.5, `rag` | 48 | -1.23 (-1.56 to -0.90) | -1.75 (-2.02 to -1.48) | **+0.52 (+0.14 to +0.91)**, 24 |
| Opus 5.5, `rag` | 28 | -0.61 (-1.12 to -0.09) | -0.79 (-1.39 to -0.18) | +0.18 (-0.53 to +0.89), 14 |

Games won: Haiku 16 and 17 of 100 with `rag` and `primer`, against 14; Sonnet 8 of 48, against 3; Opus 9 of 28, against 6.

### Equity lost per play, the judge's view

The judge is BG-83's: the TD champion at 1 ply values every legal play of every decision with a choice, and a play is charged the equity it gave away against the best (mp is a thousandth of a point; a blunder gives away more than 0.08). The baseline rows are over the games against `td-1ply` only, which is why Haiku's 71.7 here is not the tournament's 69.2, pooled over its other opponents.

| Model, strategy | Plays judged | Equity lost per play, mp (95%) | Blunders | Equal to the judge's | Plays that hit (judge's) |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | 2,225 | 71.7 (64.6 to 78.7) | 28% | 41% | 22% (18%) |
| Haiku 5.5, `rag` | 2,173 | 65.7 (59.2 to 72.1) | 25% | 44% | 20% (17%) |
| Haiku 5.5, `primer` | 2,178 | 69.4 (62.9 to 75.9) | 27% | 43% | 17% (16%) |
| Sonnet 5.5 | 1,367 | 83.1 (72.7 to 93.5) | 32% | 35% | 32% (21%) |
| Sonnet 5.5, `rag` | 1,262 | 74.1 (64.3 to 83.8) | 29% | 42% | 27% (19%) |
| Opus 5.5 | 731 | 65.2 (49.4 to 81.0) | 27% | 46% | 26% (15%) |
| Opus 5.5, `rag` | 712 | 53.8 (42.6 to 65.0) | 22% | 49% | 22% (16%) |
| `td-1ply` (all games) | 10,937 | 0.2 (0.2 to 0.3) | 0% | 99% | 24% (24%) |

The difference with the baseline, with an interval from the two standard errors (the two sets of games are different games, so the intervals are independent):

| Model, strategy | Equity lost, mp, without to with | Difference, mp (95% interval) | Blunders, without to with | Plays that hit, without to with (judge's) |
|---|---:|---:|---:|---:|
| Haiku 5.5, `rag` | 71.7 to 65.7 | -6.0 (-15.6 to +3.6) | 28% to 25% | 22% to 20% (17%) |
| Haiku 5.5, `primer` | 71.7 to 69.4 | -2.2 (-11.8 to +7.3) | 28% to 27% | 22% to 17% (16%) |
| Sonnet 5.5, `rag` | 83.1 to 74.1 | -9.0 (-23.3 to +5.2) | 32% to 29% | 32% to 27% (19%) |
| Opus 5.5, `rag` | 65.2 to 53.8 | -11.4 (-30.7 to +8.0) | 27% to 22% | 26% to 22% (16%) |

### Cost and latency

| Model, strategy | Input tokens a call | Cached tokens a call | Output tokens a call | Per game, $ | Mean s | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|
| Haiku 5.5 | 436 | 1,337 | 975 | 0.0121 | 5.7 | 0 |
| Haiku 5.5, `rag` | 934 | 1,452 | 960 | 0.0128 (+6%) | 5.4 | 0 |
| Haiku 5.5, `primer` | 417 | 9,958 | 1,053 | 0.0147 (+21%) | 5.9 | 0 |
| Sonnet 5.5 | 553 | 1,337 | 418 | 0.1552 | 4.8 | 1 |
| Sonnet 5.5, `rag` | 931 | 1,452 | 444 | 0.1707 (+10%) | 4.6 | 2 |
| Opus 5.5 | 503 | 1,337 | 789 | 0.4744 | 12.9 | 0 |
| Opus 5.5, `rag` | 933 | 1,452 | 775 | 0.4995 (+5%) | 11.9 | 0 |

The full report, with the head-to-head and benchmark tables and the largest mistakes with the models' comments, is `.knowledge/03-ai/extras/llm-strategy-2026-12/report.md`, and its figures `results.json`.

## What the numbers say

1. **The gap to TD-Gammon is still there. Certain.** With notes, every model still loses to `td-1ply` with an interval of points per game entirely below zero (Opus's, the closest, -1.12 to -0.09), and gives away 54 to 74 millipoints a play against 0.2 for the network. Nor is any model near the 27 millipoints of the 1992 evaluator PubEval in BG-83.
2. **Every secondary measure moved the right way, none is proved for a single model. Fairly sure of the direction, not of the size.** The equity lost per play fell in all four combinations (-6.0, -2.2, -9.0 and -11.4 mp), every interval including zero. The four are not independent evidence (they are the same notes on three models), so pooling the three `rag` differences by inverse variance, which the design did not plan and which is therefore exploratory, gives -7.6 mp with an interval of -14.9 to -0.2, which only just excludes zero. At about 22 to 26 judged plays a game, 6 to 11 mp is 0.13 to 0.29 points a game: if the point estimates were real, the notes would close about a tenth of Haiku's and Sonnet's gap to `td-1ply` and a third of Opus's. That is a guess at an effect, not a finding.
3. **Points per game rose in all four, and one of the four is shown: Sonnet's (+0.52, +0.14 to +0.91). Not a safe finding.** It is one interval of four that excludes zero, with no correction for four comparisons, which leaves about a one-in-five chance of such a result by luck alone. And Sonnet's baseline is the oddest number of BG-83: the weakest model by far (-1.75, worse than the cheaper Haiku, with a play quality of 83 mp), which is the sort of draw that regresses towards the middle when it is played again. With notes Sonnet's -1.23 is level with Haiku's -1.18. Its equity lost, the more sensitive measure, fell by 9 mp, within noise.
4. **The notes reduced the hit habit without removing it. Fairly sure.** The share of plays that hit fell in all four (Haiku 22% to 20%, with `primer` 17%, Sonnet 32% to 27%, Opus 26% to 22%) and stays above the judge's own 15 to 21%. Yet `primer` brought Haiku's hits down to the judge's level (17%, against 16%) and its equity lost fell by only 2.2 mp: stopping the hits does not by itself give good plays. The notes' advice on when to hit is only part of what the models lack.
5. **`rag` and `primer` are not told apart on Haiku. Certain of that, little else.** 65.7 and 69.4 mp, -1.18 and -1.21 points a game, intervals of 12 to 14 mp wide. `primer` cost 21% more a game (about 8,600 more cached tokens a call), `rag` 6%.
6. **Notes cost little and slow nothing.** `rag` adds 380 to 500 uncached input tokens and about 115 cached ones a call: 5% to 10% more a game, 0.0007 to 0.025 dollars a game. Output tokens, latency (5.7 to 5.4 s, 4.8 to 4.6 s, 12.9 to 11.9 s) and fallbacks (0, 2, 0 of 2,173, 1,264 and 712 calls) are as without notes. The models did not think longer for having something to read.
7. **What the experiment does not say.** Whether the books would help: the notes are ours, written from general theory, and the models may have known most of it already (the opening plays are the standard ones). Whether a stronger retrieval (embeddings, a larger corpus, the position's own analysis) would do better: the tests show that the keyword search finds an opening roll's note reliably, and how well it finds the others was not measured. Whether `primer` helps the dear models, or Fable: not played.

## Caveats

- **Sample sizes.** 100, 48 and 28 games, 50, 24 and 14 independent units of dice; the equity intervals are 19 to 39 mp wide for differences of 2 to 11 mp, so an effect of the size the point estimates suggest could not be told from zero with these games: it would take several times as many.
- **A baseline from other days.** The baseline games were played on 2026-12-25 and 26 and the experiment's on 2026-12-26; models change under their names (the records name the model that answered each call), and a model cannot be replayed from a seed, so the same dice do not mean the same game. The paired difference removes the luck of the rolls only until the two games diverge, after a few plays, so the pairing helps little.
- **Four comparisons, no correction**, and one pooled estimate that the design did not plan.
- **One judge, one opponent.** The judge is the TD champion at 1 ply, cubeless and the family of the opponent, so it favours the network's style, and its valuations are estimates, not rollouts. Only `td-1ply` was played, not PubEval.
- **Equity lost compares different games.** The games with and without notes diverge, so the decisions compared are not the same positions; the interval counts the variation between games, not a systematic difference in how hard the positions were.
- **The retrieval is keyword-based.** The three notes a position gets may not fit it (a reply to an opening play, a rare structure); the prompt says so, and `primer` has no such error, but did no better on Haiku.
- **We did not measure whether the models read the notes.** They are asked for a one-line comment on the play, not to cite a note; the only evidence that they use the notes is the change in the plays, which is small.
- **One setting.** One prompt, effort `medium`, one corpus, one run; `rag` at three notes (the number was fixed before the games and not tuned).
- **Prices** are those of 2026-12-25, and the baseline's costs are BG-83's.

## Reproducing it

Every command reads the keys with `--env-file .env` and never shows them; one arena process at a time, as the ledger is not locked across processes. `--max-spend-usd` counts the day's other runs, so each stage took the day's ledger when it started plus its allowance (1, 5, 6, 14 and 24 dollars for the smoke, `r1`, `r2`, `r3` and `r4`). The seed and the names of the bots are BG-83's, so the games have its dice:

```bash
EX=.knowledge/03-ai/extras/llm-strategy-2026-12
stage() {  # NAME GAMES MODEL STRATEGY CAP
  uv run backgammon-arena roundrobin $3 td-1ply --money --duplicate --games $2 --seed 20261225 --workers 12 \
    --env-file .env --record $EX/records/$1 --max-spend-usd $5 --strategy $4 --json $EX/logs/$1.log.json \
    > $EX/logs/$1.txt 2> $EX/logs/$1.err
}
stage r1-haiku-rag 100 claude-haiku-5-5 rag 52.71
stage r2-haiku-primer 100 claude-haiku-5-5 primer 54.99
stage r3-sonnet-rag 48 claude-sonnet-5-5 rag 64.46
stage r4-opus-rag 28 claude-opus-5-5 rag 82.65
```

(the caps are the ones the stages took, the day's ledger at their start plus the allowance; change them to your day's ledger. The smoke stage is the same command with `--games 4 --seed 1` into `smoke/`). The report, from the records alone, over BG-83's baseline stages and the new ones; the judge takes about eight minutes on one core without a cache (`--judgments` keeps the valuations between runs):

```bash
BASE=.knowledge/03-ai/extras/llm-tournament-2026-12/records
R=$EX/records
uv run backgammon-arena llm-report $BASE/b1-haiku-td1 $BASE/b4-sonnet-td1 $BASE/b6-opus-td1 \
  $R/r1-haiku-rag $R/r2-haiku-primer $R/r3-sonnet-rag $R/r4-opus-rag \
  --judgments judgements-1ply.jsonl.gz --results $EX/results.json > $EX/report.md
```

To see what the retrieval gives for a position without calling a model, `backgammon_ai.llm.strategy.retriever.notes_for(request)` returns the block a `rag` message carries.

## What is committed

`.knowledge/03-ai/extras/llm-strategy-2026-12/`:

- `records/`, one folder for each stage: the gzipped JSON Lines records (format in [LLM Players](16-llm-players.md); the header's `strategy` names the mode), each file under 400 KB;
- `logs/`: each stage's report, timing and spend (`.txt`, `.err`) and its match log (`.log.json`), and `stages.log`, the start and end of each stage with its cap;
- `report.md` and `results.json`: the report over the baseline and the new stages, judged;
- `smoke/`: the smoke stage, outside the analysis.

The corpus is `backend/ai/src/backgammon_ai/llm/strategy/`, and the spec and plan are `.knowledge/artifacts/tickets/BG-86/`.
