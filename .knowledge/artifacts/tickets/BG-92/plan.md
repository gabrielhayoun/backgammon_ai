# Implementation Plan: The ladder, judged by GNU Backgammon

**File:** `.knowledge/artifacts/tickets/BG-92/plan.md`
**Task ID:** BG-92
**Spec:** `.knowledge/artifacts/tickets/BG-92/spec.md`
**Created:** 2026-12-28
**Status:** Done

---

## Progress Summary

All steps are done. The code is on `ft/BG-92-ladder-gnubg-judge`; the report is `.knowledge/03-ai/24-the-ladder.md`.

## 0. Preconditions, Open Questions, and Risks

- BG-91's strategies and advisor are merged; the arena's bots and the report read the records as they are.
- GNU Backgammon has no Homebrew formula; the `gnubg-nn` wheel on PyPI is a build of the GNU sources (its project names the GNU repository), older than the project's 14-day rule.

## 1. Implementation Strategy

Play only the missing cells, with the earlier seeds, so the new games sit beside the old ones. Judge with an outside engine through the report's own walk of the records: a protocol in place of the champion's judge class, and a script that loads GNU Backgammon only when it runs.

## 2. Requirements Traceability

| Step | Success criteria |
|---|---|
| P001 | S004 |
| P002 | S003 |
| P003 | S001, S002 |
| P004 | S003, S005 |

## 3. Implementation Steps (P###)

- **P001** `arena/llm_judge.py`: the `Valuer` protocol; `judge_session` and `judge_games` take it.
- **P002** `backend/ai/scripts/gnubg_judge.py` and its tests, with a stand-in evaluation (test first).
- **P003** The stages of the spec, recorded under `documents/derived/runs/ladder/`; the networks' games against PubEval.
- **P004** Every record judged by GNU Backgammon; the wins, costs and errors gathered into `.knowledge/03-ai/extras/llm-ladder-2026-12/`; the page, the ticket and the indexes.
