# Implementation Plan: Keep training the best networks to a million games

**File:** `.knowledge/artifacts/tickets/BG-93/plan.md`
**Task ID:** BG-93
**Spec:** `.knowledge/artifacts/tickets/BG-93/spec.md`
**Created:** 2026-12-29
**Status:** Done

---

## Progress Summary

All steps are done. The model is on `ft/BG-93-longer-training`; the report is `.knowledge/03-ai/25-longer-training.md`.

## 0. Preconditions, Open Questions, and Risks

- BG-88's run folders hold each network's exact 300,000-game state (float64 weights and the run's settings); the committed models are their float32 copies.
- BG-92's judge is merged.

## 1. Implementation Strategy

Resume, never restart: the runs continue in copies of BG-88's folders, in segments of 50,000 games, each snapshot kept. Grade on fixed positions, so every snapshot meets the same decisions and the same judge; settle the promotion by the project's gate.

## 2. Requirements Traceability

| Step | Success criteria |
|---|---|
| P001 | S001 |
| P002 | S002 |
| P003 | S003 |
| P004 | S004 |

## 3. Implementation Steps (P###)

- **P001** Copy BG-88's `expert-deep` and `expert-80` runs to `runs/`; resume each to 1,000,000 games in segments of 50,000, with `--checkpoint-every 10000 --evaluate-every 50000 --evaluation-games 400`, keeping a snapshot after each.
- **P002** Grade every snapshot with GNU Backgammon on the bank games' positions (a script beside the project, like BG-92's).
- **P003** `backgammon-gate` each million-game network against its parent; `backgammon-promote --name td-expert-deep-1m` for the one that passes.
- **P004** The promoted network against GNU Backgammon's world-class setting; the page, the ticket and the indexes.
