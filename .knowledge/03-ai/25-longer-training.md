# Longer Training

[TD Variants Results](20-td-variants-results.md) trained every network for 300,000 games on one schedule and said so in its caveats. On 2026-12-28 the owner asked how good the networks can get by training on. BG-93 continues the two best at 1 ply, TD Expert Deep and TD Expert 80, from their exact 300,000-game states to 1,000,000 games, and has GNU Backgammon, the outside judge of [The Ladder](24-the-ladder.md), grade every step.

This page gives the verdict, the runs, the learning curves, the two-roll grades, the gates, the match against GNU Backgammon, the caveats and the commands to reproduce it.

## The verdict in short

- **TD Expert Deep improved, and it shows in games.** At 1,000,000 games it beats its own 300,000-game version by **+0.039 points a game** (95% interval +0.015 to +0.063) over 10,000 duplicate-dice games at 0 ply, so it is promoted beside the others as `td-expert-deep-1m`; the champion and `td-expert-deep` are unchanged.
- **GNU Backgammon sees the same gain on the same positions.** TD Expert Deep's error per move falls from 9.7 to 8.9 thousandths of a point at 0 ply, from 6.0 to 5.6 at 1 ply and from 2.9 to 2.7 at 2 plies.
- **TD Expert 80 improved less.** Its errors fall from 9.8 to 9.0 at 0 ply and from 6.2 to 5.6 at 1 ply, but against its parent it scores +0.011 points a game (-0.012 to +0.034): not a passed gate, so it is not promoted.
- **The gains come late and are small.** Both curves wander within half a thousandth a move until about 700,000 games and settle lower after: plain TD(λ) at a constant rate of 0.01 is close to flat.
- **Two rolls deep, our networks reach GNU Backgammon's "world class" band** on these positions (2.7 to 3.3 thousandths a move, the band being 2 to 5), at about 0.6 seconds a move.
- **Against GNU Backgammon's world-class setting**, the promoted network wins 4.6 games in 10 (-0.114 points a game), against 4.4 for TD Expert Deep at 300,000 games.

## The runs

| Network | From | To | Rate | Wall time | Snapshots |
|---|---|---|---|---|---|
| TD Expert Deep (`expert-v1`, 128 and 64 units) | 300,000 games | 1,000,000 | 0.01, the schedule's last | 4.9 hours | every 50,000 |
| TD Expert 80 (`expert-v1`, 80 units) | 300,000 games | 1,000,000 | 0.01 | 4.0 hours | every 50,000 |

Each run resumed from BG-88's own folder (float64 weights and the run's settings, BG-54's exact checkpoint), copied into the git-ignored `runs/`, in segments of 50,000 games under `nice -n 19` with one BLAS thread, at 37 to 47 games a second on a laptop that the ladder and GNU Backgammon's grading shared. The trainer keeps the final rate after the planned 300,000 games, so the extra games are played at 0.01.

## The learning curves

GNU Backgammon's error per move, in thousandths of a point, on the same 1,718 positions (one decision in six of BG-91's bank games, TD Expert Deep against TD Expert 80 at 1 ply), each snapshot's choice graded two rolls deep as [The Ladder](24-the-ladder.md) grades a play. A snapshot's standard error is about 0.6 at 0 ply and 0.5 at 1 ply; the snapshots meet the same positions, so their differences are less noisy than that.

| Games | TD Expert Deep, 0 ply | 1 ply | TD Expert 80, 0 ply | 1 ply |
|---|---|---|---|---|
| 300,000 | 9.7 | 6.0 | 9.8 | 6.2 |
| 350,000 | 9.9 | 6.1 | 10.1 | 6.3 |
| 400,000 | 9.7 | 6.3 | 9.7 | 6.5 |
| 450,000 | 9.6 | 5.9 | 10.5 | 6.3 |
| 500,000 | 9.3 | 5.9 | 9.6 | 6.4 |
| 550,000 | 9.1 | 5.6 | 9.8 | 6.1 |
| 600,000 | 9.5 | 6.2 | 10.0 | 6.4 |
| 650,000 | 9.4 | 6.0 | 10.1 | 6.7 |
| 700,000 | 9.1 | 5.8 | 9.7 | 6.0 |
| 750,000 | 8.7 | 5.6 | 9.3 | 5.6 |
| 800,000 | 8.7 | 5.7 | 9.4 | 5.7 |
| 850,000 | 8.8 | 5.9 | 9.2 | 5.7 |
| 900,000 | 8.9 | 6.0 | 9.9 | 5.6 |
| 950,000 | 8.7 | 5.9 | 9.3 | 5.7 |
| 1,000,000 | 8.9 | 5.6 | 9.0 | 5.6 |

The runs' own evaluation, 400 games against PubEval at 0 ply every 50,000 games (`curve-*.csv`), stays between +0.33 and +0.53 points a game throughout: at that size its noise (about ±0.12) hides gains of this order, which is why the fixed positions were graded.

## Two rolls deep

On half the positions (859), as the 2-ply bot plays: the best four plays at 0 ply, searched two plies deep.

| Network | At 300,000 games | At 1,000,000 games |
|---|---|---|
| TD Expert Deep | 2.9 (standard error 0.4) | 2.7 |
| TD Expert 80 | 3.3 | 3.1 |

## The gates

`backgammon-gate` against each network's committed 300,000-game version, 10,000 duplicate-dice games from seed 0 at 0 ply:

| Candidate | Points a game | 95% interval | Gate |
|---|---|---|---|
| TD Expert Deep, 1,000,000 games | +0.039 | +0.015 to +0.063 | passed: promoted as `td-expert-deep-1m` |
| TD Expert 80, 1,000,000 games | +0.011 | -0.012 to +0.034 | not passed |

`backgammon-promote --name td-expert-deep-1m` wrote `backend/ai/src/backgammon_ai/models/td-expert-deep-1m/` (float32 weights, 154 KB, with its gating report), so the arena knows `td-expert-deep-1m-0ply`, `-1ply` and `-2ply` (shown as "TD Expert Deep 1m"). The server's catalogue is unchanged.

## Against GNU Backgammon

As in [The Ladder](24-the-ladder.md): 1,000 pairs of cubeless money games on seed 20261229, GNU Backgammon choosing as its world-class analysis does.

| Our network, 1 ply | Games won out of 10 | Points a game, 95% interval |
|---|---|---|
| TD Expert Deep, 300,000 games (BG-92) | 4.4 (879 of 2,000) | -0.161 (-0.217 to -0.105) |
| TD Expert Deep 1m, 1,000,000 games | 4.6 (920 of 2,000) | -0.114 (-0.170 to -0.058) |

## Caveats

- **One rate.** The extra games keep the rate at 0.01; a rate that falls further, or a second schedule, might do more and was not tried.
- **Fixed positions from our own games.** The graded positions come from games between our two networks; positions of other play (Claude's, in the ladder) are harder, and every network's error there is higher (7.9 for TD Expert Deep at 300,000 games).
- **Small gains need many games.** TD Expert 80's gain of about half a thousandth a move would take tens of thousands of games to show in points; its gate is a "not shown", not a "worse".

## Reproducing it

```bash
# resume a BG-88 run (its folder copied to runs/expert-deep-long) in segments of 50,000 games
uv run backgammon-train runs/expert-deep-long --games 350000 --checkpoint-every 10000 --evaluate-every 50000 --evaluation-games 400
# ... and so on to 1,000,000, copying manifest.json and weights.npz after each segment
uv run backgammon-gate runs/gates/expert-deep-1m --champion backend/ai/src/backgammon_ai/models/td-expert-deep --games 10000 --seed 0
uv run backgammon-promote runs/gates/expert-deep-1m --name td-expert-deep-1m --champion backend/ai/src/backgammon_ai/models/td-expert-deep
```

## What is committed

The model `backend/ai/src/backgammon_ai/models/td-expert-deep-1m/`; and `.knowledge/03-ai/extras/td-long-2026-12/`: both runs' curves against PubEval from 0 to 1,000,000 games (`curve-expert-deep.csv`, `curve-expert-80.csv`), GNU Backgammon's grades of every snapshot (`grades-expert-deep.json`, `grades-expert-80.json`) and at 2 plies (`grades-2ply.json`), the two gating reports (`gates/`), the match against GNU Backgammon (`vs-gnubg-deep-1m.json`) and the segments' log (`segments.log`). The run folders and their snapshots stay in the git-ignored `runs/`.
