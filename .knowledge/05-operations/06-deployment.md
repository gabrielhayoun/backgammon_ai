# Deployment

What the platform ships as, what a production run needs, and where the project stands on hosting. The image and the stack are built; whether the platform is put on a public host is a separate decision that costs money or exposes the app, so it is the owner's, and a hosting ticket records it.

## What ships

- **One image.** The multi-stage `Dockerfile` builds the frontend with Node, installs only the server's dependency closure from `uv.lock` (with its `llm` extra, the providers' SDKs) into a virtual environment, and copies both into a slim Python image. It runs as the fixed non-root user 10001 and exposes port 8000. The training package and the dev tools are never in it. The base images are official ones at exact tags, published at least 14 days before they were chosen.
- **One process.** A single uvicorn worker serves the API, the match sockets and the built single-page app (`BG_STATIC_DIR=/app/static`); `--no-access-log` leaves the request line to the server's own logs. The match sessions and the event fan-out live in that process, so the platform runs as one instance. PostgreSQL's `LISTEN`/`NOTIFY` is the upgrade path if more are ever needed (ADR-005).
- **A health check.** The image's `HEALTHCHECK` asks `GET /api/v1/health`, which answers 503 when the database is down.
- **A Compose stack.** `compose.yaml` runs PostgreSQL 17 with a named volume, the one-shot migration job and the app, with a read-only root file system and no capabilities. The Running it page describes it.

## What production needs

The image defaults to production, which refuses to start when one of these is wrong. Nothing is baked into the image; set them in the environment of the container.

| Need | Setting | Why |
|---|---|---|
| A database | `BG_DATABASE_URL` | The server keeps every guest, session and match there. Production refuses to start without it. Run `backgammon-db upgrade head` first |
| TLS in front | a reverse proxy, `BG_COOKIE_SECURE=true` | The session cookie is `Secure` by default, and `false` is refused outside development |
| The page's origin | `BG_ALLOWED_ORIGINS` | Production names none by default, so no page may open a socket or change anything until you list its origin |
| The visitor's address | uvicorn's `FORWARDED_ALLOW_IPS` | Behind a proxy, the guest-creation limit (`BG_GUEST_SESSIONS_PER_HOUR`) counts the proxy's address otherwise |
| Metrics, if wanted | `BG_METRICS_ENABLED=true` and `BG_METRICS_TOKEN` | A token of at least 16 characters is required; keep the endpoint on a private network |
| No paid model, unless approved | leave `BG_ANTHROPIC_API_KEY` and `BG_OPENAI_API_KEY` unset | Claude and ChatGPT then do not show. With a key, `BG_LLM_DAILY_BUDGET_USD` and `BG_ARENA_PAID_MATCHES` cap the spend |

Then check the health endpoint, play one game, and read the first log lines (`server.*` events).

Size the host from the [performance page](07-performance.md): the server is one core and about 105 MiB, each match adds about 0.15 MiB, and each pool worker about 53 MiB (set `BG_POOL_WORKERS`, and the arena's `BG_ARENA_WORKERS`, to the memory the host has, not to its processors). With two workers and a hundred matches the whole server was 233 MiB on a Mac; those numbers are the starting point, and the first run on the host is the check. The operator's commands run in the container (`docker compose exec app backgammon-bots list`).

## The hosting decision

The project is solo and free, so it deploys only to a host that costs nothing and needs no card. At the time of writing the platform runs locally (`make docker-up`), and the demo video and the docs stand in for a live link. The choice of host, or the decision to stay local, belongs to ADR-016 in the Architecture chapter (ticket BG-80), which supersedes this paragraph once it is written. The Anthropic key stays unset in any public deployment.

## The documentation site

The site you are reading is built from the knowledge base and the code's docstrings. It is not published on a public address. GitHub Pages from a private repository needs a paid plan, and on the free plan the repository would have to be public; the owner has chosen neither, so `docs.yml` builds the site on every change but deploys nothing. ADR-015 records this and how to publish later.

| Task | How |
|---|---|
| Build it | `make docs`; the site is in `docs/_build/html` |
| Read it | `make docs-serve`, then open <http://localhost:8001> |
| Publish it later | Make the repository public or move to a paid plan, enable Pages with the GitHub Actions source, and set the repository variable `PAGES_ENABLED` to `true`; the next push to `main` deploys |

## Continuous integration

Pull requests run path-filtered jobs that call the same `make` targets a developer does, rolled up into one required check; `e2e.yml` runs the browser suites on pull requests and every night once enabled. The Daily workflow page of Getting started describes them.
