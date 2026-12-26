# Getting Started

## 01-setup.md - Setup
Prerequisites (Python 3.13, uv, Node 24 LTS with npm, GNU make, git, xmllint), then `make setup` and a first green `make check`.

## 02-repository-tour.md - Repository Tour
What each folder holds after M0, where new code goes, and what milestones M1 to M6 add.

## 03-daily-workflow.md - Daily Workflow
The make targets, playing locally with `make api` and `make dev`, the browser suite and its visual baselines, the database and its tests, outside bots' tokens, running the stack in Docker, branch and commit conventions, the `/prd` to `/implement` process, the checklist before a pull request, and what CI runs on pull requests and at night.

## 04-reading-the-logs.md - Reading the Logs
The server's log format (JSON or text) and its two settings, the request, connection, match and command ids that tie lines together, `jq` recipes for `make api` and `docker compose logs`, how much a quiet server writes, and every event and field a line can carry.

## 05-reading-the-metrics.md - Reading the Metrics
The metrics endpoint (`GET /metrics`): when it is on and who may read it, every metric with its labels and the bound on cardinality, and the optional Compose profile with Prometheus, one Grafana dashboard and the alert rules.
