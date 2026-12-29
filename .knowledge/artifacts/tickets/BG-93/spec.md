# Spec: Keep training the best networks to a million games, graded by GNU Backgammon

**File:** `.knowledge/artifacts/tickets/BG-93/spec.md`
**Task ID:** BG-93
**Created:** 2026-12-29
**Status:** Implemented

---

## Overview

- **Summary.** BG-88 trained every variant for 300,000 games on one schedule and said so in its caveats. On 2026-12-28 the owner asked how good the networks can get by training on. TD Expert Deep and TD Expert 80, the two best at 1 ply, resume from their exact 300,000-game states (BG-54's checkpoints) and play on to 1,000,000 games at the schedule's final rate (0.01, which the trainer keeps after the planned games). GNU Backgammon, the outside judge of BG-92, grades every snapshot.
- **Owner's rules.** No paid service: the training and the judge run on the laptop, under `nice -n 19`, with one BLAS thread. New models go beside the others; the champion is never replaced.

## Success Criteria

- **S001-TRAIN**: both runs resume from their 300,000-game states and stop at 1,000,000 games, with a snapshot every 50,000 games in the git-ignored `runs/`.
- **S002-CURVE**: GNU Backgammon grades every snapshot's choice at 0 and 1 ply on the same 1,718 positions (one decision in six of BG-91's bank games), and the first and last at 2 plies on half of them.
- **S003-GATE**: each network at 1,000,000 games is gated against its 300,000-game parent, 10,000 duplicate-dice games at 0 ply; one that passes is promoted under a new name (`td-expert-deep-1m`).
- **S004-OUTSIDE**: the promoted network plays GNU Backgammon's world-class setting, 2,000 games, as TD Expert Deep did in BG-92.

## Test Strategy

- The training, the gate and the promotion are the project's own commands, tested since M4; the model list's tests run with the new folder installed.
- Manual: the runs, the grading, the gates and the match, recorded in the report.

## Risks

- **Small gains.** Plain TD(λ) self-play flattens past a few hundred thousand games; a gain of a fraction of a thousandth a move needs the paired positions to see and tens of thousands of games to show in points.
- **One rate.** The runs keep the final rate of 0.01; a falling rate might do more and is not tried.

## Results

See `.knowledge/03-ai/25-longer-training.md`.
