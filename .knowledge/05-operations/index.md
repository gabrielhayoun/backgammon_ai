# Operations

## 01-running-it.md - Running It
The ways to run the platform (two terminals, the Compose stack, the production image alone, the metrics profile), what each keeps its data in, the stack's services and health checks, the database and its migrations, every port, and how to see that it works.

## 02-settings.md - Settings
Every `BG_` setting with its default and effect, grouped by what an operator decides: the server, guests and sessions, the built-in bots, the arena, the paid models, Docker Compose, and the clients of the server.

## 03-operators-guide.md - Operator's Guide
What the person who runs the server does, from the command line only: the `backgammon-db`, `backgammon-bots` and `backgammon-guests` commands, letting an outside AI in, switching the paid models off, tidying the database, upgrading and backing up, and what to check when something looks wrong.

## 04-reading-the-logs.md - Reading the Logs
The server's log format (JSON or text) and its two settings, the request, connection, match and command ids that tie lines together, `jq` recipes for `make api` and `docker compose logs`, how much a quiet server writes, and every event and field a line can carry.

## 05-reading-the-metrics.md - Reading the Metrics
The metrics endpoint (`GET /metrics`): when it is on and who may read it, every metric with its labels and the bound on cardinality, and the optional Compose profile with Prometheus, one Grafana dashboard and the alert rules.

## 06-deployment.md - Deployment
What ships (one image, one process, a health check, a Compose stack), what a production run needs, the free-host check of ADR-016 and the owner's local-only decision, the security review before any public exposure, the runbook for an approved deployment, and the documentation site: how it is built and read, why it is not published, and how to publish it later.

## 07-performance.md - Performance
What the server promises (PRD OQ-04): the targets for the command round trip, the throughput, a 200-event catch-up, the bots' deadlines and the memory, the benchmark's numbers with the machine and its load, where the time goes, the engine and search figures beside them, and how to run `make bench-server` and its check.
