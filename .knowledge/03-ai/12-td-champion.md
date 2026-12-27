# TD Champion

The first trained network that ships, and the rule that lets any later one replace it. BG-55 built a gate that plays a candidate network against the reigning champion (against PubEval for the first) over 10,000 duplicate-dice games, a promotion that copies a candidate into the champion's folder only on a gating report that vouches for it, and a manifest format that carries the gate's summary. It then ran the first campaign with the [TD training](11-td-training.md) learner, gated the result and committed it. This page describes the rule, the commands, the report, what the promotion refuses, the first champion and how to reproduce its gate, and what the TD bots of the [bot ladder](03-bot-ladder.md) (BG-56) must know. The design is in the BG-55 spec, `.knowledge/artifacts/tickets/BG-55/spec.md`, and the network's files in the [TD network](09-td-network.md).

## The first champion

`champion-s1`, 80 hidden units, trained for 300,000 games of self-play from seed 1, committed in `backend/ai/src/backgammon_ai/models/champion/`:

| File | What it is |
|---|---|
| `weights.npz` | the weights in float32, 65,638 bytes; SHA-256 `b43149b47395f73d78771e6a03e815068cb9d63d57e4d587cb47c9eee225ffe7` |
| `manifest.json` | a model of format 2: the provenance of the run (id, 300,000 games, seed 1, every setting) and the gate's summary |
| `gating-report.json` | the report of the gate it passed |

The gate, **TD beats PubEval with 95% confidence** (UAT-23), over 10,000 games in 5,000 duplicate-dice pairs from seed 0, both at 0 plies, recorded on 2026-12-25 on an Apple M4 Max:

```text
'champion-s1' against PubEval: 10,000 games from seed 0, both at 0 plies.
Single money games without the cube; each pair of games has the same dice, with the sides swapped.

              Wins  Win rate  95% interval    Gammons  Backgammons  Points
champion-s1  6,237     62.4%  61.4% to 63.3%    1,932          200   8,569
pubeval      3,763     37.6%  36.7% to 38.6%      858           41   4,703

Points per game for 'champion-s1': +0.387, 95% interval +0.361 to +0.412 over 5,000 pairs.
The gate is passed: the lower end of the interval, +0.361, is above zero.
Gate 1, code 598b7d39dcdac88d799fc1c2276f81699b5ca468-dirty, 107.4 seconds, finished 2026-12-25T03:27:11+00:00.
```

The network wins 62.4% of the games and 0.387 points a game, and wins more than twice as many gammons (1,932 to 858) and almost five times as many backgammons (200 to 41) as [PubEval](06-pubeval.md). The code's commit ends in `-dirty` because the gate ran on the tree of the pull request, before it was committed: the report's numbers do not depend on it, and the games are the arena's.

### The commands, as they were run

```bash
# 1. the campaign (about 54 minutes at 94.7 games a second, one process, seed 1)
uv run backgammon-train runs/champion-s1 --games 300000 --seed 1 \
    --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400

# 2. the gate, on a copy of the finished run folder (about 107 seconds)
uv run backgammon-gate runs/champion-s1-copy --games 10000 --seed 0

# 3. the promotion, into the champion's folder in the AI package
uv run backgammon-promote runs/champion-s1-copy
```

The campaign used BG-54's recipe unchanged: λ = 0.7, the rate falling from 0.1 to 0.01 over the 300,000 games, initial weights in ±0.1, one process, rounds of one game. The gate takes the run's last checkpoint, chosen before any gate was played: not the best point of the curve, which would be a lucky one. The gate's dice (seed 0) are not the curve's (seed 1, the run's), so no game of the gate was one the checkpoint was watched on. The curve of the run, over 400 duplicate-dice games at each point, with the arena's 95% interval:

| Games trained | Points a game against PubEval | 95% interval | Win rate |
|---|---|---|---|
| 0 | -2.373 | -2.428 to -2.317 | 0.0% |
| 20,000 | +0.245 | +0.106 to +0.385 | 55.5% |
| 40,000 | +0.250 | +0.108 to +0.392 | 57.0% |
| 60,000 | +0.208 | +0.070 to +0.345 | 56.3% |
| 80,000 | +0.110 | -0.023 to +0.243 | 52.3% |
| 100,000 | +0.215 | +0.083 to +0.347 | 56.3% |
| 120,000 | +0.333 | +0.201 to +0.464 | 61.0% |
| 140,000 | +0.285 | +0.152 to +0.418 | 58.0% |
| 160,000 | +0.228 | +0.101 to +0.354 | 56.5% |
| 180,000 | +0.310 | +0.178 to +0.442 | 60.3% |
| 200,000 | +0.285 | +0.155 to +0.415 | 59.8% |
| 220,000 | +0.280 | +0.151 to +0.409 | 57.5% |
| 240,000 | +0.283 | +0.154 to +0.411 | 57.8% |
| 260,000 | +0.348 | +0.228 to +0.468 | 61.5% |
| 280,000 | +0.395 | +0.263 to +0.527 | 62.5% |
| 300,000 | +0.458 | +0.326 to +0.589 | 65.3% |

From -2.37 at the start (an untrained network loses nearly every game, by gammons) the network is ahead of PubEval at 20,000 games, wanders between +0.1 and +0.3 for the next 200,000, with the 400-game intervals overlapping throughout, and climbs at the end as the rate settles at 0.01. The last point, +0.458, is on 400 games; the gate's 10,000 give +0.387. No tuning was needed, so the stop rule of the blueprint's Risk 3 (a campaign that never reaches PubEval stops and the owner decides) did not apply.

### Reproducing the gate

The gate plays the arena's duplicate series, so the arena plays the same games. Through the arena's Python interface, from the committed champion:

```python
from backgammon_ai.arena import PolicySeat, Series, play_series, summarize
from backgammon_ai.policies import PubEvalPolicy
from backgammon_ai.search import SearchPolicy
from backgammon_ai.td import TDEvaluator, load_champion

series = Series(games=10_000, seed=0, duplicate=True)
champion = PolicySeat(SearchPolicy(TDEvaluator(load_champion().network), plies=0))
summary = summarize(
    list(play_series(champion, PolicySeat(PubEvalPolicy()), series)), series
)
```

This was run on 2026-12-25 (109.7 seconds) and gave exactly the report's numbers: 0.3866 points a game, the interval 0.3609415063630809 to 0.4122584936369191, 6,237 wins, 1,932 gammons and 200 backgammons. BG-56 registered the champion in the arena as `td-0ply`, so the command line does it too, and gave the same numbers to the last digit (107.9 seconds, on 2026-12-25, with the champion loaded by the registry):

```bash
uv run backgammon-arena td-0ply pubeval --games 10000 --duplicate --seed 0
```

```text
td-0ply against pubeval: 10,000 games from seed 0.
Single money games without the cube; the players take turns at White.
Each pair of games has the same dice, with the sides swapped.

          Wins  Win rate  95% interval    Gammons  Backgammons  Points
td-0ply  6,237     62.4%  61.4% to 63.3%    1,932          200   8,569
pubeval  3,763     37.6%  36.7% to 38.6%      858           41   4,703

Points per game for td-0ply: +0.387, 95% interval +0.361 to +0.412.
Win-rate interval: Wilson score.
Points interval: normal approximation over 5,000 pairs.
```

## The rule

A candidate ships only if it beats what it replaces. `backgammon-gate` measures, `backgammon-promote` ships, and the second trusts nothing but the report of the first, checked against the files in front of it.

```mermaid
flowchart LR
    run["a training run: float64 checkpoint"]
    gate["backgammon-gate: 10,000 duplicate-dice games at 0 plies"]
    report["gating/gate-NNNN.json"]
    promote["backgammon-promote: four checks"]
    champion["models/champion/: weights.npz, manifest.json, gating-report.json"]
    run --> gate
    gate --> report
    report --> promote
    run --> promote
    promote -->|passed, matching, newest| champion
    promote -.->|foreign, failed, short, stale: refused, nothing written| report
```

### The gate

`uv run backgammon-gate CANDIDATE [--opponent auto|pubeval|champion] [--games 10000] [--seed 0] [--champion FOLDER]`.

- **The candidate** is a model folder of either dtype, usually a training run's. It is gated **as it will ship**: a champion is stored in float32, and rounding moves each weight by about 1e-8, which can change a play, so the gate plays the candidate's weights rounded to float32 (`stored_network`) and names the SHA-256 of the `weights.npz` that float32 model holds (`weights_digest`), the file promotion will write.
- **The opponent** is `auto` by default: the reigning champion if the champion's folder holds one, else PubEval. `pubeval` and `champion` force one (a champion that does not exist is an error); gating against PubEval while a champion reigns is informative, but cannot promote.
- **The games** are the arena's duplicate series, `Series(games, seed, duplicate=True)`: pairs of games with the same dice and the sides swapped, the candidate first (White in even games), both at 0 plies, single money games without the cube. 10,000 games make 5,000 independent pairs. The same candidate, opponent, games and seed give the same games, so the same points, interval and counts: only the time and the date differ between two reports.
- **The decision rule** is BG-47's: **the gate is passed when the lower end of the points-per-game 95% interval, over the pairs, is above zero**. An interval ending at exactly zero fails; a network against itself ends every pair level and fails. The interval is two-sided at 95%, so a candidate no better than its opponent passes about 2.5% of the time.
- **The exit status** is 0 when the gate is passed, 1 when it is not (the report is written all the same and the message says so: `backgammon-gate: the gate failed: the lower end of the points-per-game interval, -0.012, is not above zero`), and 2 for a usage error, files that cannot be used or a game that does not end (an untrained network can play one: the gate stops and writes no report).
- **`--games`** is even and at least 4, so that tests can play a few; the standard is 10,000, which promotion demands.

### The report

One JSON file for each gate, `gate-0001.json`, `gate-0002.json` and so on, in the candidate's `gating/` folder: the number is one more than the highest there. It is the committed `gating-report.json`, whose fields are, in order:

| Field | Holds |
|---|---|
| `format`, `format_version` | `backgammon-gating-report`, 1 |
| `number` | which gate of its candidate this was |
| `opponent_kind`, `plies` | `pubeval` or `champion`; 0 |
| `games`, `units`, `seed` | 10,000; the pairs, 5,000; the series' seed |
| `points_per_game`, `points_low`, `points_high` | the candidate's points per game and its 95% interval over the pairs |
| `win_rate`, `win_low`, `win_high` | its win rate and the Wilson interval |
| `passed` | the verdict: `points_low > 0` |
| `candidate`, `opponent` | `name` (the run's id, or `pubeval`), `weights_sha256` (`null` for PubEval), `wins`, `gammons`, `backgammons`, `points` |
| `commit` | the code's commit: `git describe --always --dirty --abbrev=40`, `unknown` without git |
| `seconds`, `finished` | the games' time, and when the gate ended, in UTC |

The reader is as strict as the model's: exact fields and types, finite numbers, intervals that hold their means, sides that add up to the games, and a `passed`, a `units` and a `plies` that agree with the rest. A report edited by hand to say it passed is refused.

### The promotion

`uv run backgammon-promote CANDIDATE [--report FILE] [--champion FOLDER]` reads the candidate's newest report (or the one named) and refuses, in this order and each with its own message, a report that is:

| Refusal | When | Error |
|---|---|---|
| **foreign** | its candidate hash is not the SHA-256 of the `weights.npz` the candidate would ship as: the candidate changed after its gate (a run that trained on), or the report is another model's | `ForeignReportError` |
| **failed** | the lower end of its interval is not above zero: the verdict is recomputed from the numbers, not read from the file | `FailedGateError` |
| **short** | it played fewer than 10,000 games: a four-game gate is a test of the tools | `ShortGateError` |
| **stale** | the candidate's `gating/` folder holds a newer report; or its opponent is not the one that reigns now: the champion whose hash it names, or PubEval when none reigns | `StaleReportError` |

A refusal exits 1 and writes nothing. The ticket names three refusals (stale, failed, foreign); the fourth closes the way round it that a lucky four-game gate would open. A candidate with no report, or a report that cannot be read, is a usage error (exit 2).

A promotion writes the three files into the champion's folder: the weights in float32, the manifest of format 2 with the report's summary, and the report. They go through a scratch folder and are moved into place, the manifest last, so a failure leaves the old champion, or a folder whose manifest the loader refuses, never a manifest that vouches for other weights. The champion's provenance is the candidate's.

## Beside the champion (BG-87)

Models that differ from the champion in one way, a wider network, the expert inputs, a second layer, are committed in folders of their own, `models/<name>/`, and never replace it: `backgammon-gate` plays them against PubEval or head to head against it, and `backgammon-promote --name` writes their folder and leaves `champion/` as it is. See [TD variants](19-td-variants.md).

## Replacing the champion

A later candidate is gated against the champion with the same command (`auto` picks it), and promoted with the same one; its manifest's summary then names the champion it beat by hash (`opponent_sha256`). The three files are replaced and the repository's history is the history of champions: no file is renamed and no history is kept beside the champion. A candidate that is only as good as the champion fails: the lower end of the interval must be above zero.

## What the bots say (BG-66)

In the product, the three network bots (TD 0-ply, 1-ply, 2-ply) comment with their own numbers, never in prose: after each play, the server asks the position analyser (BG-64) what the position the play leaves is worth to the bot's side, and the seat says it in one fixed template, the bot's name and then its win and gammon chances: `TD 2-ply: wins 61%, gammon 18%` (the gammon figure counts backgammons). The line is the `analysis` commentary of that play's event, on the socket and in the replay. A play that ends the game has no position left and no line, and a champion that cannot be loaded or a network that fails leaves the play without one. The other built-in bots, Random, Heuristic, PubEval and Heuristic 1-ply, have no numbers of their own and say nothing (PRD OQ-09), which the game room tells a guest. The code is `AnalysingSeat` in `backgammon_server.infrastructure.commentary`, which wraps the seat of every catalogue entry marked `analysed`.

## How it is tested

No test trains or gates a full run: the gate's 10,000 games take two minutes, and its report is the committed proof.

- **Format 2** (`test_td_gating_format.py`): a gated model written as version 2 with its summary last, an ungated one still as version 1, both read, the summary's every refusal, whole numbers read as floats, the same bytes every time; `weights_digest` equal to the hash `save_model` writes and `stored_network` equal to what loading gives, for float32 and float64.
- **The champion** (`test_td_champion.py`): the committed champion loads, has passed a gate, is about 65 KB, its hash agrees with its manifest and its report, its manifest's summary is the report's numbers, and it beats the Random bot over 200 duplicate-dice games.
- **The report** (`test_gating_report.py`): the JSON, the round trip, every refusal of a malformed report, the numbering of a folder.
- **The gate** (`test_gating.py`): the verdict for intervals just above, at and below zero and with no interval; a gate of four to twenty games from end to end on seeded networks (the report's shape, the float32 hash, the scripted clock, the numbering, the same seed twice); a network against itself, which ends level and fails; the committed champion against an untrained network, which passes; the choice of opponent; the commit.
- **The promotion** (`test_promotion.py`): promotion on reports written by hand, first and later champions, the files written, each refusal with its message and nothing written, the order of the refusals, a write that fails.
- **The commands** (`test_gating_cli.py`): a pass, a failed gate (exit 1), a game that never ends, usage errors, the refusals, and the two together.

## What BG-56 did with it

- **Load the champion with `load_champion()`** (`backgammon_ai.td`): it reads the committed folder, applies every check of the loader and refuses a model with no gating summary. `td_policy(plies)` is the bot, `SearchPolicy(TDEvaluator(load_champion().network), plies=...)`, and `champion_evaluator()` loads the champion once per process, when the first bot is built, however many times the arena builds one.
- **The champion is stored in float32, and the gate played it rounded**: the bots play the same network the gate measured, with the loader's float64 arithmetic.
- **`td-0ply` against `pubeval`**, `--games 10000 --duplicate --seed 0`, gives the report's numbers to the last digit (above): the gate used the arena's series and `SearchPolicy(TDEvaluator(network), plies=0)`.
- **The pickled bot carries 130 KB** of float64 arrays to a worker with each decision, which costs 24 µs a decision through a real pool: the arena's bots keep it (BG-56, Q003); the server's seats carry no network, and the pool's workers load the champion once, as they start (BG-63, Q004).
- **The report's summary is in the manifest**: `load_champion().gating` has the opponent, games, seed, points and interval, win rate, gammons, backgammons and commit, for any page that wants to show where the network comes from.
