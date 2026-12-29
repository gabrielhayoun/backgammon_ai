---
paths:
  - "backend/**/*.py"
  - "sdk/**/*.py"
  - "pyproject.toml"
---

# Backend rules

These complement `AGENTS.md`; the standard IDs (Y/Z, PY/PZ, TY/TZ) cite the author's coding-standards catalogue, which is not published with the repository.

- **Package boundaries are architecture.**
  - `backgammon_engine` has zero runtime dependencies and does no I/O.
  - Dependencies flow `server.api` → `server.application` → engine; infrastructure implements the application's ports (ADR-002).
  - Run `uv run lint-imports` after you change imports.
- **Domain modelling.**
  - Value objects are frozen, slotted dataclasses (PY301, PY319); change them with `dataclasses.replace` (PY312).
  - Services and strategies are plain classes, not dataclasses (PZ115).
  - Ports are `typing.Protocol`s (PY102). Use an ABC only when it shares implementation (PY126).
- **Types.**
  - mypy `--strict` must pass (PY118). No `Any` (PY109); use `NewType` for ids (PY105) and `Literal` for closed sets (PY107).
  - Don't mix sync and async in one interface (PZ113).
- **Errors.** Raise custom exceptions from a per-package hierarchy (PY501, PY507). Use `assert` only for programmer errors (PY511).
- **Docstrings.** reStructuredText (PY400) on every public module, class and function (PY401). The summary line comes first (PY403); don't repeat types the hints already give (PY404).
- **Tests.**
  - Write the test first (Y415). Tests live in each package's `tests/` folder.
  - Use Hypothesis for rules invariants (Y414).
  - Prefer in-memory fakes to mocks (Z303), and assert behaviour, not implementation (Z300).
- **Before handing off:** `make check` must be green.
