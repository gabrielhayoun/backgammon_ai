# The Ladder

[LLM with the Engine](23-llm-with-the-engine.md) measured the LLM players by the equity each move gave away, as the champion network judged it. On 2026-12-28 the owner asked for results people outside backgammon can read: games won against named opponents, category by category, with the error per move kept as a bonus for the curious. The owner also pointed out that every opponent and the judge were networks this project trained. BG-92 adds two outside references: PubEval, Tesauro's published evaluator of 1993, as an opponent, and GNU Backgammon, the free engine strong players grade their own games with, as the judge and as an opponent of our networks.

This page gives the verdict, the design, the games won, our networks against GNU Backgammon, the error per move by GNU Backgammon, the cost, the caveats and the commands to reproduce it.

## The verdict in short

- **Alone, Claude wins 2.8 games in 10 against a program from 1993**, and 1.4 to 2.4 against TD-Gammon. Haiku, Sonnet and Opus are averaged with equal weight; each model's games are in the table below.
- **Knowledge does not change the scoreboard.** With the strategy notes (RAG) Claude wins 1.1 to 3.6 games in 10, with the book 1.7 to 2.8 (Haiku against PubEval and TD Expert Deep, the three models against the champion), within the noise of the models alone.
- **With TD-Gammon as a tool, Claude plays at the engine's level**: 7.0 games in 10 against PubEval (the engine alone, 6.8) and 4.5 and 5.1 against the two networks (the engine against itself, 5.0), for $0.05 a game instead of $0.20 alone.
- **Our best network wins 4.4 games in 10 against GNU Backgammon's world-class setting** (2,000 games, -0.16 points a game) and is level with its fast setting, which looks no roll ahead (4.8 games in 10, -0.02 points a game, an interval across zero).
- **GNU Backgammon's grading of 89,846 moves agrees**: Claude alone gives away 68 thousandths of a point a move, more than twice PubEval (30.5, GNU Backgammon's "beginner" band) and worse than any band of its scale; with the tool, 6.2, the "expert" band, like TD Expert Deep alone (7.9).

## The design

- **Opponents.** PubEval; the champion (`td-1ply`); TD Expert Deep at 1 ply (`td-expert-deep-1ply`), the best network of BG-91's tournament.
- **Categories.** Claude alone; with the strategy notes of BG-86 (`--strategy rag`); with TD Expert Deep's advice of BG-91 (`--strategy advice`); Haiku also with the book of BG-90. TD Expert Deep alone is the reference.
- **Games.** Cubeless money games in duplicate pairs. Haiku 60 games a cell, Sonnet 48 and Opus 28, the sizes of the earlier cells; the notes of Sonnet and Opus against PubEval and TD Expert Deep 24 and 16, added to complete the category within the quoted budget. The earlier games fill the cells already played (BG-83, BG-86 and BG-90 against the champion, BG-91 against TD Expert Deep); the new cells use their seeds (20261225 for the champion's column, 20261228 for the others), so their dice match. The two networks played PubEval 2,000 games each on seed 20261228.
- **Spend.** 19 stages, $74.33 of API calls: $13.57 on 2026-12-28 and $60.76 on 2026-12-29 (UTC days), each under the 100-dollar day.

## Games won out of 10

Claude's figure is the three models' rates averaged with equal weight, with a 95% interval; the games won of each model follow (H Haiku, S Sonnet, O Opus).

| Category | Against PubEval | Against the champion | Against TD Expert Deep |
|---|---|---|---|
| Claude alone | **2.8** (2.0 to 3.6): H 15/60, S 9/48, O 11/28 | **1.4** (0.8 to 2.0): H 14/100, S 3/48, O 6/28 | **2.4** (1.7 to 3.2): H 8/60, S 10/48, O 11/28 |
| With the strategy notes | 3.6 (2.5 to 4.7): H 18/60, S 10/24, O 6/16 | 2.2 (1.4 to 2.9): H 16/100, S 8/48, O 9/28 | 1.1 (0.4 to 1.8): H 5/60, S 3/24, O 2/16 |
| With the book | Haiku only: 2.8 (17/60) | 1.8 (1.2 to 2.5): H 17/100, S 6/48, O 7/28 | Haiku only: 1.7 (10/60) |
| With TD-Gammon as a tool | **7.0** (6.2 to 7.8): H 41/60, S 34/48, O 20/28 | **4.5** (3.6 to 5.3): H 35/60, S 21/48, O 9/28 | **5.1** (4.1 to 6.1): H 30/60, S 17/32, O 10/20 |
| TD Expert Deep alone | 6.8 (1,359 of 2,000) | 5.0 (1,006 of 2,000) | itself |
| The champion alone | 6.7 (1,340 of 2,000) | itself | 5.0 (994 of 2,000) |

## Our networks against GNU Backgammon

GNU Backgammon plays through the arena's own game loop and dice (`play_game`, `dice_source`): a policy that chooses as its analysis does, every play at 0 ply, then the best (up to eight within 0.16) two rolls deep, or the 0-ply best alone for its fast setting. 1,000 pairs of games a match, on seed 20261229.

| Our network, 1 ply | GNU Backgammon | Games won out of 10 | Points a game, 95% interval |
|---|---|---|---|
| TD Expert Deep | world class, 2 plies | **4.4** (879 of 2,000) | -0.161 (-0.217 to -0.105) |
| TD Expert Deep | fast, 0 ply | **4.8** (968 of 2,000) | -0.018 (-0.074 to +0.039) |
| The champion | world class, 2 plies | 4.2 (845 of 2,000) | -0.203 (-0.259 to -0.146) |

On the positions our networks met in the earlier games, GNU Backgammon's world-class analysis graded what each would play:

| Positions | Our network | GNU Backgammon, 0 ply | GNU Backgammon, 1 ply |
|---|---|---|---|
| TD Expert Deep's 8,941 | 7.6 | 2.8 | 2.1 |
| The champion's 17,382 | 11.0 | 3.4 | 2.7 |

The games and the grades read differently, and the games are the fair comparison between engines: a judge that shares a player's network agrees with it more than its skill earns, as the champion graded itself at 0.2 thousandths in BG-91. Our best network, looking one roll ahead, plays at the level of GNU Backgammon's network looking none.

## The error per move, graded by GNU Backgammon

`backend/ai/scripts/gnubg_judge.py` graded every decision with a choice in every record of BG-83, BG-86, BG-90, BG-91 and this ladder: 89,846 plays that the models made themselves (fallbacks left out), in thousandths of a point a move, with 95% intervals over the games. GNU Backgammon's own scale, from its manual's overall rating: under 2 supernatural, 2 to 5 world class, 5 to 8 expert, 8 to 12 advanced, 12 to 18 intermediate, 18 to 26 casual, 26 to 35 beginner, over 35 "awful".

| Player | Haiku | Sonnet | Opus | Averaged |
|---|---|---|---|---|
| Claude alone | 68.4 (63.9 to 72.8) | 82.1 (73.5 to 90.7) | 54.6 (46.1 to 63.2) | **68.4** |
| With the strategy notes | 62.2 | 72.0 | 49.4 | 61.2 |
| With the book | 70.2 | 75.9 | 53.2 | 66.4 |
| With notes from free articles | 65.1 | 76.4 | 59.1 | 66.9 |
| With solved examples | 70.5 | 83.6 | 46.8 | 67.0 |
| With TD-Gammon as a tool | 6.5 (5.6 to 7.4) | 5.8 (5.1 to 6.6) | 6.3 (5.2 to 7.4) | **6.2** |

| Engine | Plays graded | Error per move | Blunders (over 80) | GNU Backgammon's band |
|---|---|---|---|---|
| TD Expert Deep, 1 ply | 14,448 | 7.9 (7.3 to 8.4) | 2.2% | expert |
| The champion, 1 ply | 20,371 | 10.6 (10.0 to 11.1) | 3.3% | advanced |
| PubEval | 10,578 | 30.5 (28.9 to 32.0) | 12.0% | beginner |

A quarter of Claude's moves alone are blunders (21% to 28% by model), against 1.2% to 1.8% with the tool. The champion's judge of BG-91 had found the same order and nearly the same sizes for the models (54 to 83 alone, 5.7 to 6.1 with the tool); GNU Backgammon, which shares no network with ours, puts our engines lower than the champion did (7.9 and 10.6 instead of 6.2 and 0.2).

## Cost

| Category | Haiku | Sonnet | Opus | Averaged |
|---|---|---|---|---|
| Alone | $0.0126 | $0.136 | $0.458 | $0.20 a game |
| With the strategy notes | $0.0132 | $0.155 | $0.505 | $0.22 a game |
| With TD-Gammon as a tool | $0.0025 | $0.042 | $0.094 | $0.05 a game |

## Caveats

- **Wins need games.** A cell of 28 games has an interval of about 3.5 games in 10; the averaged cells have intervals of about one game in 10, and the cells within a row differ by no more than that noise (Claude alone against the two networks, 1.4 and 2.4, for one).
- **GNU Backgammon is not perfect either.** Its two-roll analysis is the standard of strong players' grading, not the truth; its scale counts checker play and cube decisions, while these games have no cube.
- **The head-to-head is cubeless.** Money games with the cube would add the networks' cube strategy (BG-58), which GNU Backgammon plays far better.
- **Licences.** GNU Backgammon is GPL: `gnubg-nn` runs beside the project through `uv run --with` and is never one of its dependencies; the judge's script holds no GNU code.

## Reproducing it

```bash
# a cell of the ladder (the others change the model, the opponent, the games, the seed and the strategy)
uv run backgammon-arena roundrobin claude-opus-5-5 pubeval --money --duplicate --games 28 --seed 20261228 \
    --workers 12 --env-file .env --record runs/ladder/l14-opus-alone-pubeval --max-spend-usd 100 --strategy none
# the networks against PubEval
uv run backgammon-arena roundrobin td-expert-deep-1ply pubeval --money --duplicate --games 2000 --seed 20261228 --workers 3
# wins and costs, then GNU Backgammon's grading of every record
uv run backgammon-arena llm-report RECORDS... --no-judge --results results.json
uv run --with gnubg-nn==1.1.0a11 python backend/ai/scripts/gnubg_judge.py gnubg-judgements.jsonl.gz RECORDS... --workers 5
```

## What is committed

`.knowledge/03-ai/extras/llm-ladder-2026-12/` holds the 19 stages' records (`records/`, the book stages with the comments that share six words with the book replaced by a marker, BG-90's rule), GNU Backgammon's judgements of every record (`gnubg-judgements/`, one file per stage, the script's single output split to keep each file small), the report and figures of the records (`report.md`, `results.json`), the grid and the errors (`analysis.json`), the networks' games against PubEval (`engines-vs-pubeval/`) and against GNU Backgammon, with the same-positions grades (`vs-gnubg/`). The free articles' notes and the book stay local, as before.
