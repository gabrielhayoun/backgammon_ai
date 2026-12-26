# Implementation Plan: Server performance targets from a benchmark (PRD OQ-04)

**File:** `.knowledge/artifacts/tickets/BG-75/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-75/spec.md`
**Task ID:** BG-75
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done; the measurements are on the owner's machine, with
PostgreSQL 16 on the host
**Last Updated:** 2026-12-26
**Completed Steps:** 12 / 12

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `test/BG-75-server-performance` from `main` at 06de32c (BG-63, BG-67, BG-74 and
  BG-76 merged); `uv sync` done.
- No Docker (the owner's request) and no CI: no `docker` command was run and `make db-up` was
  not used. PostgreSQL is the native 16 server on `127.0.0.1:55499`, with a database created
  for the benchmark (`bg75_bench`) and dropped and made again before the measured series; no
  other database on it was touched. No commit, push or pull request; nothing under
  `.github/`; the server ran on port 8175 only; no real LLM call (no Claude client is built);
  no package added.
- The machine and its load were recorded before every measured run (the header of each table
  prints them); the test suite never ran beside a measurement.

**Open questions (from spec Q###)**
- None blocking. Q004 (closed-loop clients as the stress figure), Q006 (two pool workers) and
  Q012 (margins) are worth review.

**Risks (from spec R###)**
- **R001-NOISE**, **R002-CLIENT-BOUND**, **R003-HOST-DIFFERS**: documented in the spec; the
  page repeats them where a reader would otherwise over-read a number.

## 1. Implementation Strategy

- Test first (Y415), inside out: the statistics, the reading of the process table, the
  guest's choices, the targets' verdict, the tables, the ladder, then the runs that start a
  real server. The pieces that need a server are covered by one integration test each.
- Measure before setting a target: the benchmark ran first as a tool, its figures were read,
  profiled where one looked wrong (PY601), and only then was `targets.json` written.

## 2. Requirements Traceability

- **F001**, **F002**: P001, P002, P003. **F003**, **F004**: P004. **F005**: P005.
  **F006**: P006. **F007**: P007. **F008**: P008. **F009**: P010, P011.
  **S004-PAGE**, **S005-TARGETS**, **S007-OQ04**: P010, P011. **S008-PROFILE**: P009.
  **S009-VALIDATED**: P012.

## 3. Implementation Steps (P###)

Validation: `nice -n 10 make check`, `make docs`, `pre-commit` on the changed files,
`make bench-server-check`.

- [x] **P001**: statistics and errors: `bench_stats.py`, `bench_errors.py`; tests (U001).
- [x] **P002**: the server as a process: `bench_serve.py`, `bench_process.py` (`serving`,
  `Footprint`, the process table and CPU time); tests (U002); root `pyproject.toml`
  (`pythonpath`, `mypy_path`, ruff `src`).
- [x] **P003**: the guest: `bench_guest.py` (REST, socket, command mix, samples, gate); tests
  (U003).
- [x] **P004**: `bench_runs.py`: `run_matches` and `run_catch_up`; covered by I001.
- [x] **P005**: `bench_ladder.py`: the five positions, the catalogue's seats over a real pool;
  tests (U006).
- [x] **P006**: `bench_report.py`: tables and JSON; tests (U005).
- [x] **P007**: `bench_targets.py` and the CLI `server_benchmark.py`; tests (U004, I001, I002).
- [x] **P008**: `Makefile` (`bench-server`, `bench-server-check`, `.PHONY`).
- [x] **P009**: measure and profile: the first full run on both stores, two more runs of the
  figures the targets name, a paced run and a run at 100 matches; the in-memory and PostgreSQL
  servers profiled under 25 matches with `cProfile` (a scratch script, not committed).
- [x] **P010**: `targets.json` from the medians, with their margins; the performance page
  `.knowledge/05-operations/07-performance.md` and its index entry.
- [x] **P011**: docs: PRD (OQ-04, AS-02), `AGENTS.md` (the targets, the Quick Reference, the
  variable), the server README, the architecture's quality table, the operations pages that
  point to the new one, the settings page's `BG_POOL_WORKERS` note.
- [x] **P012**: validate: `make check`, `make docs`, `pre-commit`, `make bench-server-check`.

## 4. Deviations

- **No PostgreSQL 17 container.** The PostgreSQL rows ran on PostgreSQL 16 on the host
  (`127.0.0.1:55499`), since Docker is off; the ticket's `make db-up` is the way to run the
  same on the pinned image, and the benchmark takes any URL (`BG_BENCH_DATABASE_URL`).
- **The loopback is macOS's.** The measurements are those of an Apple M4 Max laptop running
  macOS, not of the Linux container the platform ships in; the page says so beside every
  number and sets the targets with a margin for the difference.
- **The regression check is local.** Adding it to the nightly workflow changes `e2e.yml`,
  which needs the owner's approval; `make bench-server-check` runs by hand.
