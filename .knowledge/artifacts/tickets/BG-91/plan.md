# Implementation Plan: The LLM players with the engine, and a full tournament of the trained networks

**File:** `.knowledge/artifacts/tickets/BG-91/plan.md`
**Task ID:** BG-91
**Spec:** `.knowledge/artifacts/tickets/BG-91/spec.md`
**Created:** 2026-12-28
**Status:** Done

---

## Progress Summary

All steps are done. The code is on `ft/BG-91-llm-engine-aids`; the report is `.knowledge/03-ai/23-llm-with-the-engine.md`.

## 0. Preconditions, Open Questions, and Risks

- The models of BG-88 are committed; the arena's TD bots load them by name.
- The judge stays BG-83's (the champion at 1 ply), so every condition is measured the same way.

## 1. Implementation Strategy

Reuse the strategy option end to end (BG-86, BG-90): three new words, and the slot that carried a corpus now carries the strategy's source (a corpus, an advisor or a bank), so the records and the report need no new format. The agent sees two protocols only, and the arena computes the aids with the judge's search.

## 2. Requirements Traceability

| Step | Success criteria |
|---|---|
| P001 | S002 |
| P002 | S002, S003 |
| P003 | S001, S004 |
| P004 | S005 |
| P005 | S006 |
| P006 | S007 |

## 3. Implementation Steps (P###)

- **P001** `backgammon_ai/advice.py`: `RankedPlay`, `Advisor`, `Example`, `ExampleSource`. Three strategy words in `llm.strategy`.
- **P002** `llm/prompt.py`: a paragraph for each strategy, `advice_text` and `examples_text`; `llm/agent.py`: `advisor=` and `examples=`, the aid in the decision's message, the engine's play under `explain` on every path; the factories pass both through. Tests first, on in-memory clients.
- **P003** `arena/llm_aids.py`: `EngineAdvisor` (the judge's search over a TD network at 0 or 1 ply, with the network's chances), `ExampleBank` (one example of each position and roll, the closest by the checkers that differ), `write_bank`; `arena/llm_bots.py` checks and names the source; `--advisor` and `--examples-bank` in the options and both commands.
- **P004** `backend/ai/scripts/example_bank.py`; the bank from 240 games of two TD bots on seed 99.
- **P005** The stages of the spec, recorded under `documents/derived/runs/engine-aids/`, judged with `llm-report`, copied to `.knowledge/03-ai/extras/llm-engine-2026-12/` with their figures.
- **P006** The round-robin of the ten network bots, 2,000 games a pair from seed 20261228.
