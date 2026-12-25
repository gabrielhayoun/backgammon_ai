# Implementation Plan: ChatGPT player, one arena bot per LLM model, recorded games and a spend guard

**File:** `.knowledge/artifacts/tickets/BG-82/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-82/spec.md`
**Task ID:** BG-82
**Created:** 2026-12-25
**Status:** Completed

---

## Progress Summary

**Status:** Implemented on `ft/BG-82-llm-players-recorded-arena`; left uncommitted for the owner.
**Last Updated:** 2026-12-25
**Completed Steps:** 14 / 14

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branched from `origin/main` at `25a227a`, fast-forwarded to `99ae5b1` (BG-59 merged) before any file of the arena was changed.
- The owner's keys are in a git-ignored `.env` that no tool opens; the arena reads it through `--env-file`. Docker is off.

**Open questions:** none; Q001 to Q010 are decided in the spec. **Risks:** R001 to R003 of the spec.

## 1. Implementation Strategy

- **Order.** Leaves first (dotenv, prices, settings), then the neutral port and both clients, then the arena's ledger, recording and hooks, then the bots and the commands, then docs and the live smoke.
- **Test-first** (Y415); the AI suite runs at each checkpoint, and no step calls a network.
- **Boundaries** (ADR-002, ADR-014): only `llm.anthropic_client` imports `anthropic`, only `llm.openai_client` imports `openai`, and only `arena.llm_bots` imports `backgammon_ai.llm`.

## 2. Requirements Traceability

- **F001**: P001. **F002**: P003. **F003**: P005. **F004**: P004. **F005**: P002. **F006**: P003. **F007**: P010. **F008**: P006. **F009**, **F010**: P008, P009. **F011**: P007, P011. **F012**: P012. **F013**: P013.
- **N001**: P005, P010. **N002**: P005, P008, P011. **N003**: P007. **N004**: every step. **N005**: P008.

## 3. Implementation Steps (P###)

- [x] **P001-DEPENDENCY**: `uv add --package backgammon-ai --optional llm "openai>=3.66.0,<3.67"`; check the upload date in `uv.lock` (2026-12-07); import contracts for `openai` (protected, importer `backgammon_ai.llm.openai_client`) and `backgammon_ai.llm` (importer `backgammon_ai.arena.llm_bots`). **Files**: `backend/ai/pyproject.toml`, `pyproject.toml`, `uv.lock`. **Validation**: `uv run lint-imports`.
- [x] **P002-PRICING**: `llm/pricing.py`, with tests for each model's cost, snapshots, unknown models and the cached-token rule (F005, E001-E003).
- [x] **P003-NEUTRAL-PORT**: rename `Claude*` port types to `Llm*`; `LlmAgent` with a provider name, `latency`, `cost_usd`, `before_call`; `ClaudeAgent` and `OpenAIAgent` (F002, F006, Q001).
- [x] **P004-SETTINGS**: `LlmSettings` base, `ClaudeSettings`, `OpenAISettings` with their variables (F004).
- [x] **P005-OPENAI-CLIENT**: `llm/openai_client.py` over a fake transport; the Claude client omits `fallbacks` for Haiku (F003, E005, N001).
- [x] **P006-ENV-FILE**: `arena/envfile.py` (F008, E006).
- [x] **P007-LEDGER**: `arena/spend.py`: the ledger, the gate, the scheduling rule and the daily file (F011).
- [x] **P008-RECORDING**: `arena/recording.py`: records, collector, tape, writer with rolling, reader and replay (F009, F010, N005).
- [x] **P009-HOOKS**: `Tape` and `more()` in `play_session`, `play_series`, `play_unit`/`play_matches` (C009).
- [x] **P010-LLM-BOTS**: `arena/llm_bots.py`, `arena/instruments.py`, the registry's entries and the conftest (F007, E007).
- [x] **P011-COMMANDS**: the four options on both commands, the series command's recording and guard, exit status 3 (F009, F011).
- [x] **P012-ROUND-ROBIN**: agent bots in round-robins on threads, recording and the guard (F012, Q008).
- [x] **P013-DOCS**: `16-llm-players.md`, the arena page, bot ladder, indexes, README, `AGENTS.md`, ADR-014's note, the epic and the ticket overview (F013).
- [x] **P014-VALIDATION-AND-SMOKE**: `make check`, `make docs`, pre-commit; the two live smoke games under a 2 USD cap, recorded in the scratchpad.
