# Setup

This page takes a fresh clone to a green `make check`. Most of the time goes into downloading dependencies.

## Prerequisites

| Tool | Version | How to get it | Used for |
|---|---|---|---|
| Python | 3.13 | Nothing to do: uv installs the version pinned in `.python-version` when it is missing | The backend packages and the Python tools |
| uv | A recent release | `brew install uv`, or the standalone installer from the uv documentation (`uv self update` upgrades it) | The Python workspace: dependencies, tools and commands |
| Node.js and npm | Node 24 LTS (npm comes with it) | A version manager that reads `.node-version`, such as fnm or nodenv, or the installer from nodejs.org | The frontend |
| GNU make | 3.81 or later | macOS: part of the Xcode Command Line Tools (`xcode-select --install`). Debian/Ubuntu: `sudo apt install make` | Every task goes through the Makefile |
| git | A recent release | macOS: part of the Xcode Command Line Tools. Debian/Ubuntu: `sudo apt install git` | Version control and the git hooks |
| xmllint | Any | Preinstalled on macOS. Debian/Ubuntu: `sudo apt install libxml2-utils` | `make validate-context`, which checks the coding-standards packs against their schema where a checkout has them (they are not published) |
| PostgreSQL (optional) | 16 or later; the server's tests use the version of your install, and CI uses 17 | `brew install postgresql@17` on macOS, `sudo apt install postgresql` on Debian/Ubuntu; only its programs (`initdb`, `pg_ctl`) are used, so the service need not run | The PostgreSQL tests and the development database, with no Docker (below) |
| Playwright's browsers (optional) | The version in `frontend/package.json` | `npx --prefix frontend playwright install chromium firefox webkit`, into your user cache | `make e2e` and `make e2e-native` |

**Docker is optional, and nothing needs it.** The code, the tests, the development database and the browser suites all run natively:

| What | Without Docker | With Docker (optional) |
|---|---|---|
| The PostgreSQL tests | `make db-local-up` prints a `BG_TEST_DATABASE_URL`: export it and run `make check` | They start `postgres:17.11` in a container when the variable is unset |
| A development database | `make db-local-up`, `make db-local-url`, `make db-local-down` | `make db-up`, `make db-down` |
| The browser stack suite | `make e2e-native` | `make e2e-stack` |
| The whole platform in containers | Run `make api` and `make dev` (see the daily workflow) | `make docker-up` |
| The browser suite's visual baselines | Not possible: screenshots are compared only in a Linux image | `make e2e-docker`, `make e2e-update` |

Without a PostgreSQL and without Docker, `make check` still passes: the PostgreSQL tests are skipped, each saying how to run them. CI always has them and fails if they cannot run.

## Install

```bash
git clone https://github.com/gabrielhayoun/backgammon_ai.git
cd backgammon_ai
make setup
```

`make setup` does three things:

1. `uv sync` creates `.venv` with every workspace package and the dev tools. If Python 3.13 is missing, uv downloads it first.
2. `npm ci` installs the exact frontend dependency versions from `frontend/package-lock.json`.
3. `pre-commit install` adds the pre-commit and commit-msg git hooks. They are all local hooks that run the tools just installed, so they need no network access.

## Verify

```bash
make check
```

`make check` runs the linters and format checks, the type checkers, the unit tests with their coverage gate, and the validation of the coding-standards packs where a checkout has them. CI runs the same checks, so a green `make check` means the clone is ready.

Optionally:

```bash
make docs        # build the documentation site; any warning fails the build
make docs-serve  # build it, then serve it on http://localhost:8001
make dev         # start the frontend dev server on http://localhost:3000
make e2e         # run the browser suite on Chromium, Firefox, WebKit and an iPhone profile
make e2e-native  # play real games in Chromium against the app with its production build, with no Docker
```

To run the PostgreSQL tests too, with no Docker (PostgreSQL's programs must be on the `PATH`, or named by `BG_PG_BIN`; the message of a missing install says how):

```bash
make db-local-up                                                  # a PostgreSQL in .local/postgres on 127.0.0.1:55440
export BG_TEST_DATABASE_URL=postgresql://backgammon@127.0.0.1:55440/postgres
make check                                                        # the PostgreSQL tests run instead of skipping
make db-local-down                                                # stop it; its data stays
```

The first `make docs` also installs the documentation tools (the `docs` dependency group). `make dev` starts the frontend; run `make api` in a second terminal to play (the daily workflow explains it). Before the first `make e2e`, install the browsers it drives with `npx --prefix frontend playwright install chromium firefox webkit`; they go to your user cache, not to the repository. The [daily workflow](03-daily-workflow.md) explains the browser suite and its visual baselines.

## Troubleshooting

- **`uv: command not found`.** Install uv, then open a new terminal so that your `PATH` includes it.
- **The wrong Node version.** `node --version` must start with `v24`. Switch versions with your version manager, then run `make setup` again.
- **`xmllint: command not found` during `make check`.** Install `libxml2-utils` (Debian/Ubuntu).
- **`make db-local-up` says `initdb was not found`.** Install PostgreSQL (the message gives the command). Homebrew's `postgresql@17` is keg-only and Debian's programs are off the `PATH`: name their folder, as in `BG_PG_BIN=$(brew --prefix postgresql@17)/bin make db-local-up`.
- **`make db-local-up` says the port is taken.** Another program listens on 55440, such as another checkout's database: choose a port with `BG_LOCAL_DB_PORT=55441 make db-local-up`, and use it in the URLs it prints.
- **A git hook fails with "command not found".** The hooks run tools from the project environment, so run `make setup`, then commit again.
- **Stale caches or build output.** `make clean` deletes caches and build outputs, never source files. If the dependencies themselves look broken, delete `.venv` or `frontend/node_modules` and run `make setup` again.

Next, take the [repository tour](02-repository-tour.md) and read about the [daily workflow](03-daily-workflow.md).
