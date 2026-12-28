# Deployment

What the platform ships as, what a production run needs, and where the project stands on hosting. The image and the stack are built and run locally. The owner decided on 2026-12-28 that the platform stays local: ADR-016 (accepted) records that decision and the check of the free hosts behind it, and this page keeps the security review and a runbook for the day it is reversed.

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

The project is solo and free, so it would deploy only to a host that costs nothing and needs no card. ADR-016 in the Architecture chapter (`.knowledge/artifacts/architecture/ADR-016-deployment.md`, ticket BG-80) wrote a checklist of "fully free" first and applied it on 2026-12-26 to each candidate, from the providers' own public pages.

| Candidate | Result |
|---|---|
| Hugging Face Spaces (Docker) | Fails: a Docker Space needs a paid plan (PRO, $9 a month) to create |
| Render Free | Fails: 0.1 CPU against the one core BG-75 measured, and its free database is deleted 44 days after creation |
| Koyeb, Fly.io, Google Cloud Run, Oracle Cloud, Northflank | Fail: a payment card at sign-up, or a credit that expires |
| AWS Free Plan | Fails: $100 to $200 of credit and the account closes after six months |
| **Railway Free (app) with Neon Free (database)** | **No line fails** on the pages as read: no card, up to 1 vCPU and 0.5 GB, WebSockets, a database that is never deleted |

**Where the project stands.** ADR-016 is **Accepted as the local-only decision** (2026-12-28). The owner declined to create the Neon and Railway accounts, to give a third party the private source and to expose the app, and kept the repository private. Nothing is deployed and no deployment configuration is in the repository; the platform runs on the owner's machine, and the demo video and the documentation stand in for a live link. To run what a host would run:

- natively, which needs no Docker: `make db-local-up`, `make db-migrate` (with `BG_DATABASE_URL` from `make -s db-local-url`), then `make api` and `make dev`, or the production build that the app serves itself (`BG_STATIC_DIR=frontend/dist`, after `npm --prefix frontend run build`), on <http://localhost:8000>; the Running it page lists each way;
- in containers, for whoever has Docker: `make docker-up` builds and starts the Compose stack (the production image, PostgreSQL and the migration job; Vite on port 3000 with the development override), and `make docker-down` stops it.

**If the decision is ever reversed.** A new ADR would supersede ADR-016, after the owner approves a Neon account and a Railway account (neither needs a card; Railway wants a GitHub account for its verification) and how the private source reaches Railway (its GitHub app, or an upload from the owner's machine: both give a third party the code). The sign-up would then have to confirm four things, and any failure would end the plan: no card is asked anywhere, the Trial switches to the Free plan, Railway reaches Neon, and Railway's full terms allow the use. A ticket would add the host's configuration, the migration run, the smoke test below and the live link. The Anthropic and OpenAI keys stay unset in any public deployment.

## Before any public exposure

Nothing is exposed today, so this is a review for the day it would be. It was done on paper on 2026-12-26 against the code and `SECURITY.md`. The settings are the production defaults, which the image already has; what a host adds is in the third column.

| Area | Production default | What a public host needs | Finding |
|---|---|---|---|
| Session cookie | `HttpOnly`, `SameSite=Lax`, `Secure`; the id is stored as a SHA-256 hash and never logged | Nothing: TLS ends at the host and the flag stays | Holds. `BG_COOKIE_SECURE=false` is refused outside development |
| Origin allowlist | No origin: no page may open a socket or change anything | `BG_ALLOWED_ORIGINS` the one public origin, exactly as a browser writes it | Holds. A second hostname (a preview, a custom domain) needs its own entry |
| Rate limits | 120 guests an hour for each address, 600 cookie calls a minute and 60 match starts an hour for each guest, 1,200 bot calls a minute for each token | The visitor's address behind the host's proxy | **Check.** Without `FORWARDED_ALLOW_IPS` every visitor shares the proxy's address and the guest limit locks the world out after 120 guests an hour; with `*` a client can write the address the limit counts if the proxy appends to `X-Forwarded-For` instead of replacing it. Set it to the proxy's addresses, and test a forged header on the first run |
| Metrics | Off in production; on only with a token of 16 characters or more | Leave them off | Holds. `GET /metrics` answers 404 |
| Logs | JSON, one request line, a redactor and a canary test that no secret passes (BG-73); no client address is logged | The host's log store | Holds. The host keeps them for days only (Railway Free: three) |
| Paid models | Hidden without a key | `BG_ANTHROPIC_API_KEY` and `BG_OPENAI_API_KEY` unset | Holds. Also set `BG_LLM_DAILY_BUDGET_USD=0`, so a key added by mistake is inert |
| Guest clean-up and the arena | `backgammon-guests clean-up` is a command; finished exhibitions are kept (ADR-017) | A scheduler, which free plans lack | **Gap.** The clean-up runs by hand from the owner's machine, and nothing prunes the arena's matches, which a 1 GB database will one day hold. Prune before a long-lived deployment |
| Security headers | None set by the server | HSTS, a content security policy, `X-Content-Type-Options`, `frame-ancestors`, a referrer policy | **Gap.** The host's edge may add some, which is unverified. Add them (in the server) before the address is announced |
| Bot API | Tokens are issued only by the operator's command, stored as hashes and revocable; Bearer calls carry no cookie | Run the commands from the owner's machine with the database URL | Holds. The URL is a secret: keep it out of the shell history and any file in git |
| The container | Non-root user 10001; the image writes nothing | A writable root file system (Compose's read-only one is not reproduced) and no capability limits | Accepted: the app writes nothing at run time |
| Denial of service | The limits above; one core | The host's own edge | Accepted: a determined flood is stopped by stopping the service. A demo on one core has no more |

`SECURITY.md` was brought up to date with this review: the secrets, the metrics endpoint, the paid models and the reporting channel.

## Runbook, if a deployment were ever approved

Not run: no account exists and none will be created under the current decision. It assumes ADR-016's pair, with every command run on the owner's machine against Neon's direct (not pooled) URL as `BG_DATABASE_URL`.

| Task | How |
|---|---|
| Deploy | Set the variables of the production table above on the host, plus `BG_POOL_WORKERS=2` and `BG_ARENA_WORKERS=1` (the default counts the processors the container can see, and each worker holds about 53 MiB of the 512 MiB), the one origin and `BG_DATABASE_URL`. Run `backgammon-db upgrade head` from the owner's machine before the first start and before any release that adds a migration. Deploy the image, then check `GET /api/v1/health` and the `server.ready` log line |
| Smoke test, once | A guest plays a match to its end; the host is made to sleep, or the service is restarted by hand since Railway keeps a service that holds a database connection awake, and the match resumes without a new roll; a bot token from `backgammon-bots issue` plays; the cookie is `Secure`, `HttpOnly` and `SameSite=Lax`; a page of another origin is refused (socket 1006); a forged `X-Forwarded-For` does not reset the guest limit; `/metrics` is 404; Claude is not in the picker; a log line shows no secret |
| Roll back | Redeploy the previous commit. If the release added a migration, `backgammon-db downgrade REVISION` (Alembic's own command, with `backgammon-db current` and `history` to find it) undoes it, and a downgrade may drop what its tables hold (the paid-call tables do). Neon Free has a six-hour history and no instant restore, so take a `pg_dump` before any migration |
| Rotate a secret | The database password: reset it in Neon, set the new `BG_DATABASE_URL` on the host, redeploy; sessions survive, since they live in the database. A bot token: `backgammon-bots revoke PREFIX`, then `issue`. There is no signing key, no metrics token (the endpoint is off) and no model key |
| A sleeping host | Nothing to do: the first request wakes it, the session is rebuilt from the database and a bot's turn resumes (BG-36). If a room says the match does not exist, the server has no database (the settings) |
| The credit runs out | The services stop until the next cycle and nothing is billed, since no card is on file. Lower the load (`BG_ARENA_MATCHES=0`, `BG_POOL_WORKERS=1`), and never add a card |
| The database is full | At 1 GB Neon blocks writes and deletes nothing. Run `backgammon-guests clean-up`; turn the arena off (`BG_ARENA_MATCHES=0`) so no more exhibitions are stored; as a last resort create a new database, run `backgammon-db upgrade head` and lose the matches |
| Neon's hours | 100 compute-hours a month is about 17 days of a compute that never sleeps. Keep every monitor off `GET /api/v1/health`, which asks the database, so that it can sleep when nobody plays |

## The documentation site

The site you are reading is built from the knowledge base and the code's docstrings. It is not published on a public address. GitHub Pages from a private repository needs a paid plan, and on the free plan the repository would have to be public; the owner has chosen neither, so `docs.yml` builds the site on every change but deploys nothing. ADR-015 records this and how to publish later.

| Task | How |
|---|---|
| Build it | `make docs`; the site is in `docs/_build/html` |
| Read it | `make docs-serve`, then open <http://localhost:8001> |
| Publish it later | Make the repository public or move to a paid plan, enable Pages with the GitHub Actions source, and set the repository variable `PAGES_ENABLED` to `true`; the next push to `main` deploys |

## Continuous integration

Pull requests run path-filtered jobs that call the same `make` targets a developer does, rolled up into one required check; `e2e.yml` runs the browser suites on pull requests and every night once enabled. The Daily workflow page of Getting started describes them.
