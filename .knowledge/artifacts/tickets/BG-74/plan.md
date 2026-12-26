# Implementation Plan: Prometheus metrics, and an optional dashboard and alert rules in Compose (ADR-018)

**File:** `.knowledge/artifacts/tickets/BG-74/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-74/spec.md`
**Task ID:** BG-74
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done; the profile itself was not started (Docker is off)
**Last Updated:** 2026-12-26
**Completed Steps:** 12 / 12

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-74-metrics-observability` from `main` at 2320e79 (BG-73 merged, so
  ADR-018 and the event vocabulary exist); `uv sync` done.
- No Docker (the owner's request) and no CI: no `docker` command was run, the profile was
  never started, `promtool` was not run. No commit, push or pull request; nothing under
  `.github/`; ports 8000 and 3000 untouched (the manual run uses 8174); no real LLM call
  (the fake client of the tests); nothing installed globally.
- One runtime dependency, `prometheus-client>=0.26.0,<0.27` (0.26.0 is from 2026-07-24;
  0.27.0, from 2026-12-15, is younger than 14 days), and one dev dependency already in the
  lock, `pyyaml>=6.0.2`, for the tests that parse the profile's files.

**Open questions (from spec Q###)**
- None blocking. Q003 (401 when refused, 404 when off), Q004 (a token that is set is
  always asked, production refuses to start without one), Q007 (a bot's decision is timed
  at its agent, so the pace is out) and Q013 (the image pins) are worth review.

**Risks (from spec R###)**
- **R001-CARDINALITY**, **R002-EXPOSURE**, **R003-DRIFT**, **R004-UNTESTED-PROFILE**:
  documented in the spec. R004 is the one that stays open: the first `make
  observability-up` is the owner's check.

## 1. Implementation Strategy

- Test first (Y415), inside out: the settings, the port, the adapter, the pool's load, the
  recording in the use cases, the timed agents, the delivery layer, the composition root,
  then the files. Every step keeps the whole suite green.
- The default of every collaborator is `NO_METRICS`, so no existing test changed meaning;
  the three rigs (`Harness`, `SessionRig`, `ArenaRig`, and the socket rigs) take an
  optional `metrics`.

## 2. Requirements Traceability

- **F001**: P001. **F002**: P002. **F003**: P003. **F009**: P004. **F007**, **F010**,
  **F011**: P005. **F008**: P006. **F004**, **F005**, **F006**: P007. **F012**: P008.
  **F013**: P009 and P010. **F014**: P011. **S004-BOUNDED**: P003 and P008.
  **S008-DRIFT**: P010. **S010-VALIDATED**: P012.

## 3. Implementation Steps (P###)

Validation: `nice -n 10 make check` (the PostgreSQL tests skip without Docker),
`make docs`, `pre-commit` on the changed files, and the manual run.

- [x] **P001**: the settings: `metrics_enabled` (by environment) and `metrics_token`
  (`SecretStr`, 16 characters), the refusal of metrics served without a token outside
  development, an error message that never repeats a secret; tests
  (`test_metrics_settings.py`, U001).
- [x] **P002**: the port: `application/metrics.py` (`Metrics`, `MetricsExposition`,
  `NO_METRICS`, `Sample`, `PoolSample`, `FALLBACK_REASONS`); the event `metrics.sample_failed`.
- [x] **P003**: the adapter: `infrastructure/metrics.py` (`PrometheusMetrics`, the levels'
  collector, the label bounds, `sample_names`); the import contract that keeps
  `prometheus_client` in it; tests (`test_metrics_adapter.py`, U002).
- [x] **P004**: `PolicyPool.load()` and `PoolLoad`; tests (`backend/ai/tests/test_pool.py`,
  U003).
- [x] **P005**: recording in the application: `HandleTurnCommand` (applied, repeated),
  `MatchSession` (an exhibition's end, once, on the transition), `MatchSessions`
  (`exhibitions_running`), `StartExhibition` (a start, paid or not), `UsageRecorder` (a
  paid call); the rigs' `metrics`; tests (`test_metrics_recording.py`, U004).
- [x] **P006**: the timed agents: `infrastructure/timed.py` (`TimedAgent`, `TimedSeating`);
  tests (`test_timed_seating.py`, U004).
- [x] **P007**: the delivery layer: `api/metrics.py` (the endpoint and its access rules),
  `RequestLog` (requests, `/metrics` as a quiet route), `SocketConnection` (open, closed
  with its code), the refusals of the match socket, the bot socket and the Bot API's REST
  command, `/metrics` as a path of the server for the single-page app; tests
  (`test_api_metrics.py`, U005).
- [x] **P008**: the composition root: `catalogue_bot_ids`, `server_sampler`, the metrics
  built when the settings ask, the seatings timed, `create_app` serving the route; tests
  (`test_metrics_wiring.py`, `test_metrics_scenarios.py`, I001, I002) including the hundred
  matches.
- [x] **P009**: the profile: the services and volumes of `compose.yaml`, the pass-through
  of the two settings, `make observability-up` and `observability-down`.
- [x] **P010**: the files: `observability/` (Prometheus's configuration and rules,
  Grafana's data source and provider, the dashboard) and the drift test
  (`test_observability_files.py`, `test_metrics_contract.py`, I003).
- [x] **P011**: docs: the operator's page `05-reading-the-metrics.md` and its index entry,
  the event in `04-reading-the-logs.md`, `AGENTS.md`, the server README, `architecture.md`,
  the repository tour and the daily workflow.
- [x] **P012**: validate: `make check`, `make docs`, `pre-commit`; the manual run on port
  8174 (a guest, a match against Random, a refused command, `/metrics`), its output saved.

## 4. Deviations

- **`promtool check rules` and `check config`** were not run: Docker is off and nothing may
  be installed globally. The rules file is parsed as YAML and every expression is checked
  against the registry by the drift test.
- **The profile was never started** and the dashboard never looked at in Grafana. The
  files were written to Grafana's and Prometheus's documented formats and are checked by
  the parse, shape and drift tests; the first run is the owner's.
- **The process collector** serves nothing on macOS (it reads `/proc`), so the manual run
  shows no `process_*`; the container, being Linux, does.
- **`pyyaml`** joins the dev group, declared though it was already in the lock through
  other tools: the tests parse YAML.
