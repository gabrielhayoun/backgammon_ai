# TD Variants Results

The campaign that [TD Variants](19-td-variants.md) prepared, run and read (BG-88). Four networks that differ from the champion in one stated way were trained for 300,000 games each with the champion's recipe, gated at 10,000 duplicate-dice games against PubEval and against the champion and against each other, timed, rated in a round-robin and added, the best of them, to the server's catalogue. This page gives the protocol, the learning curves, the gates, the head-to-head results that say which change helped, the speed, the ratings, the catalogue and the verdict, then the caveats and the commands to reproduce it. The data are committed in `.knowledge/03-ai/extras/td-variants-2026-12/`.

## The verdict in short

- **The hand-crafted inputs helped, and nothing else did.** With the same 80 hidden units, `td-expert-80` beats the champion by **+0.114 points a game** (95% interval +0.089 to +0.139) over 10,000 duplicate-dice games, and beats PubEval by +0.452 where the champion's +0.387 is the bar. Every expert network that played a raw one beat it, by +0.076 to +0.114 points a game (against the champion, or against `td-raw-160`), whatever its size.
- **Width did not help.** `td-raw-160` (twice the hidden units, the raw inputs) is level with the champion: -0.020 points a game, interval -0.045 to +0.005. On the expert inputs, 160 units against 80 are level too: -0.011, interval -0.034 to +0.012.
- **A second hidden layer did not help either.** `td-expert-deep` (128 then 64 units) is level with `td-expert-80` (+0.011, interval -0.011 to +0.034) and with `td-expert-160` (+0.015, interval -0.008 to +0.038).
- **It costs speed.** The expert inputs make a decision about four times slower at 0 plies (0.21 ms against 0.05 ms) and about 1.5 times slower at 1 ply (10.6 ms against 6.9 ms), and training about 1.7 times slower than `td-raw-160` (2.3 times slower than the champion's shape in BG-87's smoke runs); every decision is far inside the server's 5-second deadline.
- **In matches with the cube the picture is blurrier.** At 0 plies the expert bots are rated 80 to 190 points above the champion's (1764 to 1871 against 1684); at 1 ply the five networks are not separated (1817 to 1868). The round-robin's 60 matches a pair cannot say more.
- **Two variants are added to the server's catalogue**, each at 0 and 1 ply: `td-expert-80` (the cheapest) and `td-expert-deep` (the highest points a game against PubEval), four bots after the ladder, whose own bots are as they were.
- **Three variants beat the champion; replacing it is the owner's decision.** The best nominal result, and the cheapest of the three, is `td-expert-80`. The champion's folder is untouched.

## How it was run

Every run is the champion's campaign (BG-55) with one thing changed. The champion's own manifest is the reference:

| Setting | Value, for every run |
|---|---|
| Seed | 1 (the weights' draw and every game's dice) |
| Games | 300,000, one process, rounds of one game |
| λ, initial weights | 0.7, within ±0.1 |
| Learning rate | 0.1 falling in a straight line to 0.01 over the 300,000 games (`--planned-games 300000`) |
| Curve | the network at 0 plies against PubEval in 400 duplicate-dice games from the run's seed, at the start and every 20,000 games |
| Checkpoint | every 10,000 games |
| Gate | the last checkpoint, chosen before any gate was played, at 10,000 games from seed 0 |

| Run | Encoding | Hidden layers | Parameters | Changes from the champion | Training time (two runs at once) |
|---|---|---|---|---|---|
| `raw-160` | `tesauro-196-v1` | 160 | 32,325 | the width | 1.5 hours, 52.7 games a second |
| `expert-80` | `expert-v1` | 80 | 18,805 | the inputs | 2.7 hours, 31.1 games a second |
| `expert-160` | `expert-v1` | 160 | 37,605 | the inputs and the width | 2.6 hours, 31.5 games a second |
| `expert-deep` | `expert-v1` | 128, 64 | 38,021 | the inputs and a second layer | 3.1 hours, 26.7 games a second |

The runs went in two chains at once, each process under `nice -n 19` with one BLAS thread, on an Apple M4 Max laptop that other software shared (load averages from 3 to 14, once more than 200 for a few minutes), on 2026-12-27 and 2026-12-28; the games a second are therefore lower bounds, 25% to 50% below the smoke trainings' (BG-87) on a quieter machine. A game of the finished networks lasts 53 to 57 moves. Each run was a chain of segments of 20,000 games that resume from the checkpoint, which is exact (BG-54): the weights are the ones an uninterrupted run would have made. The commands:

```bash
uv run backgammon-train runs/raw-160 --games 20000 --planned-games 300000 --seed 1 --hidden-layers 160 \
    --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400
uv run backgammon-train runs/raw-160 --games 40000 --planned-games 300000 \
    --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400   # and so on to 300,000
# the same for expert-80 (--encoding expert-v1 --hidden-layers 80), expert-160 (... 160)
# and expert-deep (... 128,64)
```

**A mistake that changed nothing in the weights.** A resumed `backgammon-train` takes the run's own settings but not the command's options: a segment that gave only `--games` evaluated every 1,000 games on 200 games and checkpointed every 1,000. This happened in the first segments of `raw-160` (up to 34,000 games) and `expert-160` (up to 21,000) before it was noticed and the chains were restarted with the full options. The learning is unaffected (an evaluation never changes the run), and the 200-game points are kept in `curve-raw-160-extra.csv` and `curve-expert-160-extra.csv`, but they are not part of the curves below, which are all the protocol's 400-game points. The two runs' points at 20,000 games (and `raw-160`'s at 40,000) were played by the right segments.

## The learning curves

Points a game against PubEval at 0 plies, 400 duplicate-dice games from seed 1 at each point (the same dice for every run and every point), the champion's curve from [TD Champion](12-td-champion.md):

| Games | TD Raw 80 (champion) | TD Raw 160 | TD Expert 80 | TD Expert 160 | TD Expert Deep |
|---|---|---|---|---|---|
| 0 | -2.373 | -2.655 | -2.380 | -2.365 | -2.315 |
| 20,000 | +0.245 | +0.087 | +0.372 | +0.228 | +0.253 |
| 40,000 | +0.250 | +0.110 | +0.318 | +0.443 | +0.198 |
| 60,000 | +0.208 | +0.128 | +0.425 | +0.380 | +0.330 |
| 80,000 | +0.110 | +0.352 | +0.365 | +0.398 | +0.507 |
| 100,000 | +0.215 | +0.380 | +0.345 | +0.430 | +0.432 |
| 120,000 | +0.333 | +0.323 | +0.360 | +0.412 | +0.417 |
| 140,000 | +0.285 | +0.282 | +0.390 | +0.497 | +0.410 |
| 160,000 | +0.228 | +0.365 | +0.420 | +0.453 | +0.375 |
| 180,000 | +0.310 | +0.240 | +0.487 | +0.448 | +0.315 |
| 200,000 | +0.285 | +0.450 | +0.443 | +0.470 | +0.477 |
| 220,000 | +0.280 | +0.233 | +0.333 | +0.485 | +0.420 |
| 240,000 | +0.283 | +0.440 | +0.260 | +0.472 | +0.495 |
| 260,000 | +0.348 | +0.470 | +0.365 | +0.485 | +0.445 |
| 280,000 | +0.395 | +0.330 | +0.403 | +0.398 | +0.520 |
| 300,000 | +0.458 | +0.395 | +0.440 | +0.460 | +0.480 |

The 95% interval of a point is about ±0.13 (the data folder's `curve-*.csv` have every interval), so the curves are noisy and neighbours are not separated by a point. Read them in the large:

- **The expert networks learn from the start.** Their first point, at 20,000 games, is +0.23 to +0.37; the champion's is +0.245 and `td-raw-160`'s +0.087. After 20,000 games the champion wanders between +0.11 and +0.40 and climbs only in its last 40,000 games, while the expert networks stay between +0.2 and +0.52 for the rest of the run.
- **The mean of the 15 points from 20,000 games on** is +0.282 for the champion, +0.306 for `td-raw-160`, +0.382 for `td-expert-80`, +0.430 for `td-expert-160` and +0.405 for `td-expert-deep`; of the last five points, +0.353, +0.373, +0.360, +0.460 and +0.472. The expert networks are above the raw ones by both measures, and the order among the three of them is not the same in the curves and in the gates, which is what noise looks like.
- **After the first 20,000 games no curve shows a trend beyond its noise,** but the champion's, which climbs in its last 60,000 games as the rate settles at 0.01. More games, or a rate that falls more slowly, might lift every network, and this campaign cannot say whether the larger ones would gain more from it.

```mermaid
xychart-beta
    title "Points per game against PubEval, from 20,000 games (lines: champion, raw 160, expert 80, expert 160, expert deep)"
    x-axis ["20k", "40k", "60k", "80k", "100k", "120k", "140k", "160k", "180k", "200k", "220k", "240k", "260k", "280k", "300k"]
    y-axis "points per game" 0 --> 0.7
    line [0.245, 0.250, 0.208, 0.110, 0.215, 0.333, 0.285, 0.228, 0.310, 0.285, 0.280, 0.283, 0.348, 0.395, 0.458]
    line [0.087, 0.110, 0.128, 0.352, 0.380, 0.323, 0.282, 0.365, 0.240, 0.450, 0.233, 0.440, 0.470, 0.330, 0.395]
    line [0.372, 0.318, 0.425, 0.365, 0.345, 0.360, 0.390, 0.420, 0.487, 0.443, 0.333, 0.260, 0.365, 0.403, 0.440]
    line [0.228, 0.443, 0.380, 0.398, 0.430, 0.412, 0.497, 0.453, 0.448, 0.470, 0.485, 0.472, 0.485, 0.398, 0.460]
    line [0.253, 0.198, 0.330, 0.507, 0.432, 0.417, 0.410, 0.375, 0.315, 0.477, 0.420, 0.495, 0.445, 0.520, 0.480]
```

The lines are in the table's column order.

## The gates

Each variant was gated at 10,000 games in 5,000 duplicate-dice pairs from seed 0, both at 0 plies, single money games without the cube (`backgammon-gate`), as it ships, in float32. The gate against the champion was played first and the one against PubEval last, which promotion needs (it demands the candidate's newest report).

**Against PubEval** (the champion's gate was +0.387, interval +0.361 to +0.412, 6,237 wins, 1,932 gammons and 200 backgammons):

| Model | Points a game | 95% interval | Win rate | Gammons / backgammons won | PubEval's gammons / backgammons | Passed |
|---|---|---|---|---|---|---|
| `td-raw-160` | +0.389 | +0.363 to +0.415 | 61.7% | 2,044 / 225 | 872 / 39 | yes |
| `td-expert-80` | +0.452 | +0.427 to +0.476 | 65.4% | 1,873 / 199 | 765 / 34 | yes |
| `td-expert-160` | +0.445 | +0.420 to +0.470 | 65.0% | 1,838 / 223 | 746 / 41 | yes |
| `td-expert-deep` | +0.460 | +0.435 to +0.484 | 65.9% | 1,856 / 188 | 736 / 38 | yes |

**Against the champion** (`champion-s1`, the committed one):

| Model | Points a game | 95% interval | Win rate | Gammons / backgammons won | Champion's gammons / backgammons | Passed |
|---|---|---|---|---|---|---|
| `td-raw-160` | -0.020 | -0.045 to +0.005 | 48.7% | 1,394 / 55 | 1,314 / 66 | no |
| `td-expert-80` | +0.114 | +0.089 to +0.139 | 55.2% | 1,324 / 54 | 1,205 / 60 | yes |
| `td-expert-160` | +0.076 | +0.052 to +0.101 | 53.5% | 1,296 / 38 | 1,185 / 64 | yes |
| `td-expert-deep` | +0.093 | +0.068 to +0.118 | 54.2% | 1,354 / 42 | 1,222 / 62 | yes |

All four pass the gate against PubEval and are promoted. Against the champion, `td-raw-160` does not pass: its interval holds zero; the three expert networks pass, with intervals that do not hold zero. All four win more gammons than the champion and fewer backgammons than it, and the expert networks' win rates against PubEval (65.0% to 65.9%) are some 3 points above the champion's (62.4%) and `td-raw-160`'s (61.7%).

## Which change helped

The gates against the champion mix two things (the training and the shape); to separate them, the networks played each other, with the same series (10,000 games from seed 0, 0 plies). Each row is a change and the pair that isolates it:

| Change | Pair (first against second) | Points a game | 95% interval | Verdict |
|---|---|---|---|---|
| the inputs, at 80 units | `td-expert-80` against the champion | +0.114 | +0.089 to +0.139 | helped |
| the inputs, at 160 units | `td-expert-160` against `td-raw-160` | +0.111 | +0.086 to +0.136 | helped |
| the inputs, 80 units against twice the width | `td-expert-80` against `td-raw-160` | +0.107 | +0.082 to +0.132 | helped, and beats a network with 72% more parameters |
| the width, on the raw inputs | `td-raw-160` against the champion | -0.020 | -0.045 to +0.005 | no difference |
| the width, on the expert inputs | `td-expert-160` against `td-expert-80` | -0.011 | -0.034 to +0.012 | no difference |
| a second layer, against the 80 | `td-expert-deep` against `td-expert-80` | +0.011 | -0.011 to +0.034 | no difference |
| a second layer, against the 160 (the same parameters) | `td-expert-deep` against `td-expert-160` | +0.015 | -0.008 to +0.038 | no difference |

**It was the inputs, by about 0.11 points a game**: +0.107 to +0.114 in three independent pairs, each with a 95% interval of ±0.025 and none near zero. For scale, the champion beats PubEval by 0.39 points a game: the inputs add over a quarter of that on the champion's own ground. **It was not the size**: neither doubling the first layer on either kind of input nor a second layer moved the result by more than the intervals' width (about ±0.025), and the point estimates for the width are slightly negative. The reading that fits is that at 300,000 games and this learning rate the 80-unit network is not the limit; the inputs give it positions' features (shots, escapes, primes) that it would otherwise have to find from the points alone, which the smoke trainings (BG-87) had shown it does faster, and which here it still does better after the same number of games.

## Speed

Decision time of each model's bot, in this process, through `Policy.choose_play`, on 300 decisions with dice from seeded games of the champion (22.7 legal plays on average), one process with one BLAS thread, after an untimed pass, on a quiet machine (load average 3.5), 2026-12-28:

| Model | 0 plies: median / mean / 95th percentile (ms) | Decisions a second | 1 ply, top 8: median / mean / 95th percentile (ms) | Decisions a second |
|---|---|---|---|---|
| `td-raw-80` (the champion) | 0.053 / 0.071 / 0.168 | 14,000 | 6.9 / 9.7 / 27.4 | 103 |
| `td-raw-160` | 0.057 / 0.080 / 0.202 | 12,600 | 7.2 / 10.3 / 27.3 | 98 |
| `td-expert-80` | 0.212 / 0.249 / 0.451 | 4,020 | 10.6 / 14.5 / 39.2 | 69 |
| `td-expert-160` | 0.217 / 0.257 / 0.472 | 3,890 | 10.8 / 15.3 / 40.6 | 65 |
| `td-expert-deep` | 0.216 / 0.258 / 0.477 | 3,880 | 11.2 / 15.6 / 41.2 | 64 |

The expert encoding is the whole difference: a network of 160 units or two layers costs a few percent more than one of 80, the inputs cost about 0.2 ms at 0 plies and about 4 to 6 ms more at 1 ply, where a decision encodes thousands of positions. The 1-ply bots are about 60 to 140 times slower than the 0-ply ones, and every bot decides in a few percent of the server's 5-second deadline (`BG_BOT_DEADLINE`); the 95th percentile of the slowest, `td-expert-deep` at 1 ply, is 41 ms. The server's pool adds its round trip (about 0.3 ms, BG-63) to each of these. Training is slower too: 31 games a second for `td-expert-80` against 53 for `td-raw-160` in this campaign, with the machine shared (the champion's own campaign made 94.7 on a quieter one), a cost that is paid once.

## Ratings

The variants joined the ladder through a seeded round-robin and FIBS ratings, with BG-59's protocol (matches to 5 points with the cube up to 64 and the Crawford rule, duplicate dice, the bots' cube strategy; see [Ratings](15-ratings.md)) reduced to fit the CPU budget:

| | BG-59's first run | This run (BG-88) |
|---|---|---|
| Field | 6 bots: Random, Heuristic, PubEval, Heuristic 1-ply, TD 0-ply, TD 1-ply | 14 bots: those six and the eight bots of the four variants, at 0 and at 1 ply |
| Pairs, matches a pair | 15 pairs, 100 | 91 pairs, **60** (the reduction) |
| Matches, games | 1,500 matches, 5,183 games | 5,460 matches, 17,682 games |
| Seed | 1 | 4 |
| Time, with two workers | 1,065 s (with four) | 2,519.7 s (2.2 matches a second) |
| PubEval, 1,000 duplicate-dice money games | 5 bots, 1,033 s | 13 bots, 1,159.8 s, from seed 1 (so the ladder's six figures are the same games as before) |

The report `backend/ai/src/backgammon_ai/models/ratings.json` was **regenerated**: this run continues from the committed report (run 1 stays in every bot's history) and is its run 2. The ratings after it, best first (matches are over both runs for the ladder's six bots, which also played run 1):

| Bot | Rating | Matches won | Win rate | Points a game against PubEval (1,000 games) |
|---|---|---|---|---|
| `td-expert-deep-0ply` | 1871 | 501 of 780 | 64.2% | +0.504, +0.423 to +0.585 |
| `td-1ply` | 1868 | 898 of 1,280 | 70.2% | +0.512, +0.431 to +0.593 |
| `td-expert-160-1ply` | 1863 | 500 of 780 | 64.1% | +0.525, +0.448 to +0.602 |
| `td-expert-80-1ply` | 1861 | 513 of 780 | 65.8% | +0.563, +0.484 to +0.642 |
| `td-raw-160-1ply` | 1843 | 494 of 780 | 63.3% | +0.590, +0.508 to +0.672 |
| `td-expert-deep-1ply` | 1817 | 492 of 780 | 63.1% | +0.553, +0.472 to +0.634 |
| `td-expert-160-0ply` | 1797 | 465 of 780 | 59.6% | +0.431, +0.353 to +0.509 |
| `td-expert-80-0ply` | 1764 | 472 of 780 | 60.5% | +0.493, +0.415 to +0.571 |
| `td-0ply` | 1684 | 804 of 1,280 | 62.8% | +0.410, +0.329 to +0.491 |
| `td-raw-160-0ply` | 1645 | 405 of 780 | 51.9% | +0.450, +0.372 to +0.528 |
| `heuristic-1ply` | 1370 | 551 of 1,280 | 43.0% | +0.144, +0.066 to +0.222 |
| `pubeval` | 1186 | 427 of 1,280 | 33.4% | 0, by definition |
| `heuristic` | 1183 | 438 of 1,280 | 34.2% | +0.013, -0.070 to +0.096 |
| `random` | 256 | 0 of 1,280 | 0.0% | -2.503, -2.547 to -2.459 |

**What the ratings say.**

- **At 0 plies the expert inputs are ahead**, as in the gates: the three expert bots are rated 1764 to 1871, 80 to 190 points above `td-0ply` (1684), which is above `td-raw-160-0ply` (1645). Head to head in the 5-point matches, `td-0ply` won 79 of its 180 matches against the three expert 0-ply bots (43.9%).
- **At 1 ply the five networks are not separated.** The 1-ply bots of the champion and of the four variants are rated 1817 to 1868, and `td-1ply` won 91 of 180 matches against the three expert 1-ply bots (50.6%). A search a roll ahead, and the cube strategy, seem to give back what the inputs gave at 0 plies; but a pair of 60 matches has an interval of about ±12 points of win rate, so the run does not say it is exactly nothing.
- **A rating is noisy.** BG-59 measured a standard deviation of 16 to 23 points from the order of the matches alone and 27 to 48 between blocks of 25 matches a pair; at 60 matches a pair, a rating moves by a few tens of points from a seed to another, and the ranking within the groups above (the three 1-ply expert bots, `td-expert-deep-0ply` above its own 1-ply bot) is not a finding. A wider, earlier run of 12 of these bots (seed 2, 100 matches a pair, without Random and Heuristic; not committed) had `td-0ply` winning 145 of 300 matches against the three expert 0-ply bots (48.3%): the two together are 224 of 480 (46.7%), which says the expert 0-ply bots are slightly ahead, by less than the money games' 55% suggest.
- **The ladder moved down, and kept its order.** The report continues, so the ladder's six bots changed: `td-1ply` 2068 to 1868, `td-0ply` 1917 to 1684, `heuristic-1ply` 1612 to 1370, `pubeval` 1382 to 1186, `heuristic` 1459 to 1183, `random` 559 to 256. Rating points are all but conserved, and eight bots that entered at 1500 and ended above it took them from the others. Only the differences mean something, and runs of other sizes and fields are not comparable (see [Ratings](15-ratings.md)). Their points per game against PubEval are unchanged, to the digit (the same games), their histories hold run 1, and the order of the ladder that BG-63's test guards, Random, Heuristic and PubEval (level, in either order), Heuristic 1-ply, TD 0-ply, TD 1-ply, still holds.
- **Two things went wrong on the way, and cost only time.** A first round-robin of the 14 bots at 100 matches a pair was stopped by the two-hour limit of a single command before it wrote its log; a second, of the 12 bots without Random and Heuristic, rated into the report, left those two on the old scale, above Heuristic 1-ply, and was not kept. This run replaced both, with 60 matches a pair.


## The server's catalogue

Four bots are added to `GET /api/v1/bots`, after the ladder's seven and before Claude's, under new keys (`backend/server/src/backgammon_server/infrastructure/catalogue.py`: `VARIANT_BOTS`, `variant_entries`, `built_in_entries`). The ladder's seven entries, their ids, ratings and order are as they were; the seats are `ModelPolicy` values, which find their model in the pool worker's cache as `ChampionPolicy` finds the champion (`warm_models` loads the champion and every installed variant as a worker starts), and a model that cannot be loaded makes its bots unavailable, logged once.

| Rung | Id | Name | Rating | Points a game against PubEval | Decision time, mean (in-process) |
|---|---|---|---|---|---|
| 8 | `bot-td-expert-80-0ply` | TD Expert 80, 0-ply | 1764 | +0.493 | 0.25 ms |
| 9 | `bot-td-expert-deep-0ply` | TD Expert Deep, 0-ply | 1871 | +0.504 | 0.26 ms |
| 10 | `bot-td-expert-80-1ply` | TD Expert 80, 1-ply | 1861 | +0.563 | 14.5 ms |
| 11 | `bot-td-expert-deep-1ply` | TD Expert Deep, 1-ply | 1817 | +0.553 | 15.6 ms |

**Which, and why.** The strongest variants are the three on the expert inputs, and they are level (the gates, above): so the catalogue takes the cheapest, `td-expert-80` (+0.114 against the champion, 18,805 parameters), and the one with the highest points a game against PubEval, `td-expert-deep` (+0.460, two layers), which gives a guest two different networks to meet. `td-expert-160` has twice the parameters of `td-expert-80` and no better result, and `td-raw-160` is the champion's equal, so neither is added; no 2-ply bot is added (the ladder's own `td-2ply` is the slow one already). They are listed by depth, the cheaper network first, and their ratings are shown beside them without reordering them: the 0-ply and 1-ply bots of a network are not separated by a rating run of this size.

**What it costs.** A decision of an expert bot takes 0.25 ms at 0 plies against 0.07 ms for the champion's, and 14.5 to 15.6 ms at 1 ply against 9.7 ms, one process, on a quiet machine, plus the pool's round trip of about 0.3 ms (the Speed section above): all of it far inside the 5-second deadline, and cheaper than `td-2ply`, which the server's budget keeps to 4 seconds. A model is 75 to 150 KB of weights in float32 and twice that in memory, loaded once for each pool worker at its start: about 1 MB for the champion and the four variants together.

**What they do not do yet.** After each play the ladder's TD bots say their own chances, computed by the champion's network (BG-64, BG-66); a variant bot would say the champion's chances under its own name, which is wrong, so the four say nothing and the game room tells a guest so, as for Random and Heuristic. A per-model analyser is the next step if the numbers are wanted. The picker and the leaderboard read the catalogue and need no change: they show the four with their ratings. The browser suites (`make e2e-stack`) were not run for this ticket, since they need Docker.


## Caveats

- **One seed for each model.** A model is one run: another seed would give other weights, and the gates measure the networks as they are, not the training process. The differences of +0.11 are well above the noise of a gate (±0.025), but a single run cannot say how much of the difference between two expert networks (all within ±0.03 points a game) is the shape and how much is the draw. The three expert networks are, for this campaign, a tie.
- **Gates at 0 plies, without the cube.** Every gate and the curves are single money games without the cube at 0 plies, as the champion's was; how the models compare with the cube, in matches, is the round-robin's (above); how they compare when searching deeper, the 1-ply bots' there.
- **300,000 games, one schedule.** The campaign follows the champion's recipe so that the shape is the only variable. A larger network may need more games or another rate, and the expert inputs might need less; neither was tried. BG-93 later continued TD Expert Deep and TD Expert 80 to 1,000,000 games at the final rate: [Longer Training](25-longer-training.md).
- **The curves are noisy** (400 games a point, ±0.13) and the gates are what to trust, as the champion's page says of its own curve.
- **The shot count over-counts** in rare positions (the rule that both dice must be played, BG-87); the networks learn from the count as it is.
- **The runs shared the machine** with other software, so the times are lower bounds.

## Reproduce it

```bash
# the four trainings, as above, then for each run in runs/:
uv run backgammon-gate runs/expert-80 --opponent champion --seed 0
uv run backgammon-gate runs/expert-80 --opponent pubeval --seed 0       # the newest: promotion reads it
uv run backgammon-promote runs/expert-80 --name td-expert-80
# a head-to-head between two variants, the opponent being a promoted folder:
uv run backgammon-gate runs/expert-160 --opponent champion \
    --champion backend/ai/src/backgammon_ai/models/td-expert-80 --seed 0
# the speed
VECLIB_MAXIMUM_THREADS=1 uv run python backend/ai/benchmarks/td_models_speed.py \
    --models td-raw-80 td-raw-160 td-expert-80 td-expert-160 td-expert-deep
# the ratings: one round-robin of 14 bots, then FIBS ratings continued from the committed report
VECLIB_MAXIMUM_THREADS=1 uv run backgammon-arena roundrobin random heuristic pubeval heuristic-1ply \
    td-0ply td-1ply td-raw-160-0ply td-expert-80-0ply td-expert-160-0ply td-expert-deep-0ply \
    td-raw-160-1ply td-expert-80-1ply td-expert-160-1ply td-expert-deep-1ply \
    --matches 60 --length 5 --cube --duplicate --seed 4 --workers 2 --json round-robin-seed4.json
VECLIB_MAXIMUM_THREADS=1 uv run backgammon-arena ratings round-robin-seed4.json \
    --out backend/ai/src/backgammon_ai/models/ratings.json --date 2026-12-28 \
    --pubeval-games 1000 --pubeval-seed 1 --workers 2   # seed 1: the ladder's PubEval figures stay the same games
```

The data in `.knowledge/03-ai/extras/td-variants-2026-12/`:

| File | What it holds |
|---|---|
| `curve-champion.csv`, `curve-raw-160.csv`, `curve-expert-80.csv`, `curve-expert-160.csv`, `curve-expert-deep.csv` | each curve: games, points a game, 95% interval, win rate, games of the point (the champion's from its page) |
| `curve-raw-160-extra.csv`, `curve-expert-160-extra.csv` | the 200-game points of the segments run with the default options (see above) |
| `gates/<model>-vs-<opponent>.json` | the 13 gating reports: each variant against the champion and PubEval, and the five head-to-head pairs |
| `speed.txt` | the speed benchmark's output |
| `logs/train-<run>.log` | each training's log, with the machine's load at each segment |
| `roundrobin-seed4.json.gz`, `roundrobin-seed4.txt` | the round-robin's log (gzipped; the SHA-256 of the uncompressed file, which the ratings report holds, is `d08c03588c489a686546f67c473120cb2fa6dcd334a5514e20dad0e9276140ad`) and its report |
| `ratings-seed4.txt` | the ratings run's table |
