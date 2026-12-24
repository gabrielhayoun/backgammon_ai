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
| xmllint | Any | Preinstalled on macOS. Debian/Ubuntu: `sudo apt install libxml2-utils` | `make validate-context`, which checks the coding-standards packs against their schema |

Docker is optional for the code: `make check` runs without it, and a local run skips the PostgreSQL tests with a message. It is needed for the browser suite's visual baselines, which are made and compared in a Linux image (`make e2e-docker`, `make e2e-update`), for the PostgreSQL tests and `make db-up`, and for the Docker Compose stack (`make docker-up`).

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

`make check` runs the linters and format checks, the type checkers, the unit tests with their coverage gate, and the validation of `.claude/context`. CI runs the same checks, so a green `make check` means the clone is ready.

Optionally:

```bash
make docs        # build the documentation site; any warning fails the build
make docs-serve  # build it, then serve it on http://localhost:8001
make dev         # start the frontend dev server on http://localhost:3000
make e2e         # run the browser suite on Chromium, Firefox, WebKit and an iPhone profile
make e2e-stack   # play real games in those browsers against the Docker stack (needs Docker)
```

The first `make docs` also installs the documentation tools (the `docs` dependency group). `make dev` only starts the frontend for now; the backend server arrives in M2. Before the first `make e2e`, install the browsers it drives with `npx --prefix frontend playwright install chromium firefox webkit`; they go to your user cache, not to the repository. The [daily workflow](03-daily-workflow.md) explains the browser suite and its visual baselines.

## Troubleshooting

- **`uv: command not found`.** Install uv, then open a new terminal so that your `PATH` includes it.
- **The wrong Node version.** `node --version` must start with `v24`. Switch versions with your version manager, then run `make setup` again.
- **`xmllint: command not found` during `make check`.** Install `libxml2-utils` (Debian/Ubuntu).
- **A git hook fails with "command not found".** The hooks run tools from the project environment, so run `make setup`, then commit again.
- **Stale caches or build output.** `make clean` deletes caches and build outputs, never source files. If the dependencies themselves look broken, delete `.venv` or `frontend/node_modules` and run `make setup` again.

Next, take the [repository tour](02-repository-tour.md) and read about the [daily workflow](03-daily-workflow.md).
