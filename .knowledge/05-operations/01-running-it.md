# Running It

The ways to run the platform, from a developer's two terminals, with or without a database of their own, to the production image in Docker Compose. Docker is optional: every way but the last two runs without it. Setting up the toolchain is the Setup page of Getting started; every variable named here is on the Settings page of this chapter.

## Which way to run it

| Way | Command | What runs | Where the data lives |
|---|---|---|---|
| Two terminals | `make api` and `make dev` | The API on port 8000 with reload and the development settings, and the frontend on port 3000 | In memory: restarting the API forgets every guest and match |
| The same, with a database, no Docker | `make db-local-up`, `export BG_DATABASE_URL="$(make -s db-local-url)"`, `make db-migrate`, then `make api` | As above, with a PostgreSQL server that the programs on your `PATH` run, on `127.0.0.1:55440` | PostgreSQL, in `.local/postgres` (git-ignored): a match survives a restart |
| The same, with Docker's database | `make db-up`, `export BG_DATABASE_URL=...` (the command prints it), `make db-migrate`, then `make api` | As above, with the Compose database on `127.0.0.1:55432` | PostgreSQL in a named volume: a match survives a restart |
| The whole stack | `make docker-up` | PostgreSQL, the migration job, the app and, in development, Vite on port 3000 | PostgreSQL in a named volume |
| The production image alone | `COMPOSE_FILE=compose.yaml make docker-up` | The app serving the built frontend itself on port 8000 | PostgreSQL in a named volume |
| The metrics profile | `make observability-up` | The stack plus Prometheus and Grafana | As the stack |

`make db-local-down`, `make db-down` and `make docker-down` stop what they started and keep the data. Only `docker compose down --volumes` (the Compose volume) or deleting `.local/postgres` (the native database) removes it, with every match in it.

## Two terminals

```bash
make api   # http://localhost:8000, the API's documentation at /api/v1/docs
make dev   # http://localhost:3000, forwarding /api and /ws to the API
```

Open <http://localhost:3000>. The page, its session cookie and its socket stay on port 3000, the origin the API admits in development. To play against Claude, export the key for the command: `set -a; . ./.env; set +a; make api`.

## A database without Docker

`make db-local-up` runs a PostgreSQL server from the programs on your `PATH` (`initdb` and `pg_ctl`: `brew install postgresql@17`, or `sudo apt install postgresql` and `BG_PG_BIN` for Debian's folder), and prints the two URLs to export:

```bash
make db-local-up                                   # the first time it creates .local/postgres
export BG_DATABASE_URL="$(make -s db-local-url)"   # postgresql://backgammon@127.0.0.1:55440/backgammon
make db-migrate
make api
make db-local-down                                 # the data stays; db-local-up starts it again
```

- **Local only.** It listens on `127.0.0.1:55440` (`BG_LOCAL_DB_PORT` changes the port) over TCP, with no Unix socket and with trust authentication for the local user `backgammon`: there is no password, and nothing else on the machine can reach it. It is development data, not a deployment (the Deployment page).
- **Its own data, its own server.** The folder is `.local/postgres` of the checkout, which git ignores, so each worktree has a database of its own. `make db-local-down` stops the server of that folder and no other: a PostgreSQL that runs elsewhere is never touched.
- **For the tests too.** `export BG_TEST_DATABASE_URL=postgresql://backgammon@127.0.0.1:55440/postgres` lets the PostgreSQL tests create and drop their own `bg_test_*` databases on this server, with no container; they never touch `backgammon`.

## The stack in Docker

`make docker-up` builds the images, starts the services and waits until every health check passes.

| Service | What it is | Health check |
|---|---|---|
| `db` | `postgres:17.11`, its data in the named volume `backgammon-ai_db-data` | `pg_isready` |
| `migrate` | A one-shot job that runs `backgammon-db upgrade head` from the app's image, then exits; running it again changes nothing | none: it ends |
| `app` | One uvicorn worker that serves the API, the match sockets and the built single-page app | `GET /api/v1/health`, which answers 503 when the database does not answer within three seconds |
| `web` | Vite's dev server, only in the development override | the page answers |

- **Two files.** `compose.yaml` runs the production image: it mounts nothing from the host, and the app's container is not root (user 10001), has a read-only file system and no Linux capabilities. `compose.override.yaml` is the development layer that Compose merges in by itself: reload, Vite, and the database's port on `127.0.0.1`.
- **A restart loses nothing.** The app keeps its guests, sessions and matches in the database, so `docker compose restart app` leaves a match where it was, with the same dice, and a match against a bot plays on by itself.
- **One instance, one worker.** The match sessions and the event fan-out live in that process. There is no Redis (ADR-005 in the Architecture chapter).
- **Defaults are for development.** The stack speaks plain HTTP, so it defaults to `BG_ENV=development` and an insecure cookie. The image itself defaults to production. The Deployment page says what changes.

## The database

- `make db-migrate` applies the migrations to the database `BG_DATABASE_URL` names (`backgammon-db`, which wraps Alembic) and refuses when the variable is unset. The Compose `migrate` job does the same before the app starts.
- The PostgreSQL tests never use this database: they create databases of their own on the server `BG_TEST_DATABASE_URL` names, or, when it is unset, in a container that testcontainers starts.
- Production refuses to start without `BG_DATABASE_URL`, and a server without it in development says so at start-up.

## Ports

| Port | What listens |
|---|---|
| 8000 | The API (`make api`, or the Compose app, which also serves the built frontend); `BG_PORT` changes the Compose one |
| 3000 | The frontend's dev server (`make dev`, or Vite in the development stack) |
| 3100 | The dev server of the browser suite (`make e2e`) |
| 8001 | The docs preview (`make docs-serve`) |
| 55432 | The Compose database, on `127.0.0.1` only (`BG_DB_PORT`) |
| 55440 | The database of `make db-local-up`, on `127.0.0.1` only (`BG_LOCAL_DB_PORT`) |
| 9090 and 3300 | Prometheus and Grafana, with the `observability` profile (`BG_PROMETHEUS_PORT`, `BG_GRAFANA_PORT`) |

`make api` and `make dev` use the ports of the Compose app and Vite, so stop one before starting the other. Everything the Compose stack publishes listens on `127.0.0.1` only.

## Seeing that it works

1. `GET /api/v1/health` answers 200. It answers 503 when the database is down.
2. The page at the frontend's address shows the landing page; **Play a bot** starts a game.
3. The logs show one line for each request and socket, with request, connection, match and command ids (Reading the logs).
4. With the metrics on, `GET /metrics` shows `backgammon_database_up 1` (Reading the metrics).
