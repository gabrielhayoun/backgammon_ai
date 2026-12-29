# Backgammon AI: one entry point for the Python workspace and the React frontend.
# Run `make help` to list the targets. Works with GNU Make 3.81 (the macOS default).

SHELL := /bin/bash
.DEFAULT_GOAL := help

# Python workspace members that get type-checked and dependency-checked one by one.
# The nightly run of .github/workflows/e2e.yml lists the backend's, one job per package;
# the SDK's and the MCP server's tests run in every other run of the suite.
PY_PACKAGES := backend/engine backend/ai backend/protocol backend/server backend/training sdk/python sdk/mcp
FRONTEND := frontend
NPM := npm --prefix $(FRONTEND)
DOCS_OUT := docs/_build/html

# The backend's PostgreSQL tests run postgres:17.11 with testcontainers (BG-35), unless
# BG_TEST_DATABASE_URL names a PostgreSQL server that runs already (make db-local-up
# starts one with no Docker, BG-85): then they create their own databases on it and use no
# container. The container's reaper (Ryuk) would mount the Docker socket, so it stays off:
# the tests stop their container themselves.
export TESTCONTAINERS_RYUK_DISABLED := true

# The development database (BG-37) is compose.yaml's `db` service, which the override
# publishes on 127.0.0.1:$(BG_DB_PORT) (exported, so Compose reads it too). DB_URL is
# the URL Compose builds for the containers, with this machine's address. Make does not
# read the git-ignored .env that Compose does: a BG_DATABASE_PASSWORD set only there
# must also be in the shell for the printed URL to be right.
export BG_DB_PORT ?= 55432
BG_DATABASE_PASSWORD ?= backgammon
DB_URL = postgresql://backgammon:$(BG_DATABASE_PASSWORD)@127.0.0.1:$(BG_DB_PORT)/backgammon

# The browser suite's Linux image (BG-17): the official Playwright image at the exact
# @playwright/test version, read from package.json when a target needs it, so that its
# browsers always match the test runner. It runs as linux/amd64, like GitHub's runners,
# even on an Apple Silicon Mac. Files leave the container as tar streams on stdout; no
# host folder is ever mounted.
PLAYWRIGHT_VERSION = $(shell node -p "require('./$(FRONTEND)/package.json').devDependencies['@playwright/test']")
E2E_IMAGE = backgammon-ai-e2e:$(PLAYWRIGHT_VERSION)
E2E_PLATFORM := linux/amd64
E2E_RUN = docker run --rm --ipc=host --platform $(E2E_PLATFORM) $(E2E_IMAGE)
# What runs in the image: the whole suite, whose report and traces come back into
# frontend/, or the visual specs with --update-snapshots, whose baselines come back into
# frontend/e2e/. Playwright writes to stderr, the archive to stdout, and pipefail keeps
# the suite's exit status. The *-run targets use an image that is already built: CI
# builds it once with its layer cache (BG-18).
E2E_SUITE = set -o pipefail; $(E2E_RUN) sh -c \
	'npx playwright test >&2; status=$$?; tar -cf - playwright-report test-results; exit $$status' \
	| tar -C $(FRONTEND) -xf -
E2E_BASELINES = set -o pipefail; $(E2E_RUN) sh -c \
	'npx playwright test visual- --update-snapshots >&2 && tar -cf - -C e2e __screenshots__' \
	| tar -C $(FRONTEND)/e2e -xf -

# The stack suite (BG-30) plays real games against the production image with PostgreSQL:
# compose.e2e.yaml, laid over compose.yaml (never over the development override), runs
# the app and, as a one-off service, the browser suite's image with its own config
# (playwright.stack.config.ts). The runner shares the app's network, so no port opens
# on this machine. The runner keeps its name until the report has been copied out with
# `docker cp` (a tar stream, like the playground suite's; Compose's own progress lines
# would corrupt a stream on stdout), then it and the stack, the database included, are
# removed whatever the result. A run that was killed leaves its runner behind: remove it
# with `docker rm bg-e2e-runner` (the project's name and -runner) before the next run.
# E2E_STACK_PROJECT names the Compose project, so two checkouts never share containers;
# E2E_APP_IMAGE tags the app image, which never replaces compose.yaml's :local one.
E2E_STACK_PROJECT ?= bg-e2e
E2E_APP_IMAGE ?= backgammon-ai-app:e2e
E2E_STACK_RUNNER = $(E2E_STACK_PROJECT)-runner
E2E_STACK = PLAYWRIGHT_VERSION=$(PLAYWRIGHT_VERSION) E2E_IMAGE=$(E2E_IMAGE) \
	E2E_APP_IMAGE=$(E2E_APP_IMAGE) docker compose --project-name $(E2E_STACK_PROJECT) \
	--file compose.yaml --file compose.e2e.yaml
E2E_STACK_SUITE = result=0; \
	$(E2E_STACK) run --name $(E2E_STACK_RUNNER) --no-TTY e2e || result=$$?; \
	docker cp $(E2E_STACK_RUNNER):/repo/frontend/stack-results - | tar -C $(FRONTEND) -xf - || true; \
	docker rm $(E2E_STACK_RUNNER) > /dev/null 2>&1; \
	$(E2E_STACK) down --volumes --remove-orphans; exit $$result

.PHONY: help setup dev test test-backend test-properties test-frontend e2e e2e-image \
	e2e-image-tag e2e-docker e2e-docker-run e2e-update e2e-update-run e2e-stack \
	e2e-stack-build e2e-stack-run lint lint-backend lint-frontend format typecheck \
	typecheck-backend typecheck-frontend size-frontend lighthouse e2e-prod e2e-native \
	readme-assets clip clips clip-smoke check bench bench-search bench-server bench-server-check docs docs-serve \
	validate-context format-context clean

help: ## List the available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install Python and Node dependencies and the git hooks
	uv sync
	$(NPM) ci
	uv run pre-commit install --install-hooks

dev: ## Start the frontend dev server on http://localhost:3000; run make api beside it to play
	$(NPM) run dev

# Development settings: browsers may refuse a Secure cookie over http://localhost, so the
# session cookie goes without it here, which the settings refuse in production.
# The server logs each request itself (BG-73), so uvicorn's access log is off; set
# BG_LOG_FORMAT=json to read the logs with jq (.knowledge/05-operations/04-reading-the-logs.md).
.PHONY: api
api: ## Run the API on http://localhost:8000 with reload and development settings
	BG_ENV=development BG_COOKIE_SECURE=false uv run uvicorn backgammon_server.main:create_app \
		--factory --reload --reload-dir backend --host 127.0.0.1 --port 8000 --no-access-log

test: test-backend test-frontend ## Run all unit tests

test-backend: ## Run the Python tests with branch coverage (fails under 90%, or the engine, the bot SDK and the MCP server under 100%)
	uv run pytest --cov --cov-report=term-missing
	uv run coverage report --include='*/backgammon_engine/*' --fail-under=100
	uv run coverage report --include='*/backgammon_bot/*' --fail-under=100
	uv run coverage report --include='*/backgammon_mcp/*' --fail-under=100

# Coverage tracing roughly doubles the cost of the property tests, and it does not need
# 2,000 examples per property to reach every branch. CI therefore checks coverage with
# the quick default profile (test-backend) and runs the strong profile here, untraced.
# PYTEST_ARGS adds pytest arguments: the nightly run of e2e.yml runs one package per job,
# as in: HYPOTHESIS_PROFILE=nightly make test-properties PYTEST_ARGS=backend/engine
test-properties: ## Run the Python tests at the ci Hypothesis profile (2,000 examples per property), without coverage; PYTEST_ARGS adds pytest arguments
	HYPOTHESIS_PROFILE=$${HYPOTHESIS_PROFILE:-ci} uv run pytest -q $(PYTEST_ARGS)

test-frontend: ## Run the frontend unit tests with the coverage gates (src/domain >= 95%, src/shared >= 90%)
	$(NPM) run test:coverage

# The browser suite is never part of `check`: it needs browsers, and its screenshots are
# compared only in the Linux image.
e2e: ## Run the Playwright suite here: Chromium, Firefox, WebKit, iPhone 13 (screenshots compare only in the image)
	$(NPM) run e2e

# Behind a TLS-intercepting proxy, npm in the image needs the root certificate that
# NODE_EXTRA_CA_CERTS points to: its content goes in as a build secret (empty otherwise).
e2e-image: ## Build the browser suite's Linux image (the Playwright image at the package.json version)
	E2E_NPM_CA="$$(cat "$${NODE_EXTRA_CA_CERTS:-/dev/null}")" docker build \
		--platform $(E2E_PLATFORM) --file $(FRONTEND)/e2e/Dockerfile \
		--secret id=npm-ca,env=E2E_NPM_CA \
		--build-arg PLAYWRIGHT_VERSION=$(PLAYWRIGHT_VERSION) --tag $(E2E_IMAGE) .

# The name=value lines suit $GITHUB_OUTPUT: e2e.yml builds the images from them with its
# own cache, so the tags and the version have one source, this Makefile.
e2e-image-tag: ## Print the browser image's Playwright version and tag, and the app image's tag, as name=value lines (e2e.yml builds the images from them)
	@echo "version=$(PLAYWRIGHT_VERSION)"
	@echo "tag=$(E2E_IMAGE)"
	@echo "app_tag=$(E2E_APP_IMAGE)"

e2e-docker: e2e-image ## Run the whole Playwright suite in the Linux image, screenshots included; copies the report back
	$(E2E_SUITE)

e2e-docker-run: ## Like e2e-docker, in the image already built (CI builds it with its layer cache)
	$(E2E_SUITE)

e2e-stack-build: ## Build the stack suite's two images: the app (the production image) and the browser runner
	$(E2E_STACK) build app e2e

e2e-stack: e2e-stack-build ## Play real games in the four browser profiles against the production image with PostgreSQL (compose.e2e.yaml); copies the report to frontend/stack-results/
	@$(E2E_STACK_SUITE)

e2e-stack-run: ## Like e2e-stack, with the two images already built (CI builds them with its layer cache)
	@$(E2E_STACK_SUITE)

e2e-update: e2e-image ## Regenerate changed and missing visual baselines in the Linux image, into frontend/e2e/
	$(E2E_BASELINES)

e2e-update-run: ## Like e2e-update, in the image already built (CI's manual run with task: baselines)
	$(E2E_BASELINES)

lint: lint-backend lint-frontend ## Lint everything and check formatting

lint-backend: ## ruff, formatting, import contracts and declared dependencies
	uv run ruff check .
	uv run ruff format --check .
	uv run lint-imports
	@for pkg in $(PY_PACKAGES); do \
		echo "deptry $$pkg"; (cd $$pkg && uv run deptry src) || exit 1; \
	done

lint-frontend: ## ESLint and the Prettier check
	$(NPM) run lint
	$(NPM) run format:check

format: ## Auto-format and auto-fix Python and TypeScript code
	uv run ruff check --fix .
	uv run ruff format .
	$(NPM) run format

typecheck: typecheck-backend typecheck-frontend ## Type-check everything

typecheck-backend: ## mypy --strict on each Python package (code, tests, benchmarks, examples, scripts) and the shared test set-up
	@for pkg in $(PY_PACKAGES); do \
		echo "mypy $$pkg"; benchmarks=$$(test -d $$pkg/benchmarks && echo $$pkg/benchmarks); \
		examples=$$(test -d $$pkg/examples && echo $$pkg/examples); \
		scripts=$$(test -d $$pkg/scripts && echo $$pkg/scripts); \
		uv run mypy $$pkg/src $$pkg/tests $$benchmarks $$examples $$scripts || exit 1; \
	done
	uv run mypy backend/conftest.py docs/assets/compose.py

typecheck-frontend: ## TypeScript compiler, no emit
	$(NPM) run typecheck

# The wire contract (ADR-006, BG-25): the server exports contracts/openapi.json, and
# @hey-api/openapi-ts generates the TypeScript client from it into GENERATED_API; both
# are committed, never edited by hand. check-types regenerates both into a temporary
# folder (the generator's config reads GEN_API_INPUT and GEN_API_OUTPUT) and compares
# them with the working tree, which it never writes to.
CONTRACT := contracts/openapi.json
GENERATED_API := $(FRONTEND)/src/shared/api/generated

.PHONY: gen-types check-types
gen-types: ## Export contracts/openapi.json, then regenerate the TypeScript client from it
	uv run export-contracts $(CONTRACT)
	$(NPM) run gen:api

check-types: ## Fail if regenerating would change contracts/openapi.json or the generated client
	@tmp=$$(mktemp -d) && trap 'rm -rf "$$tmp"' EXIT && \
	uv run export-contracts "$$tmp/openapi.json" && \
	GEN_API_INPUT="$$tmp/openapi.json" GEN_API_OUTPUT="$$tmp/generated" $(NPM) run gen:api && \
	status=0 && \
	{ diff -ru $(CONTRACT) "$$tmp/openapi.json" || status=1; } && \
	{ diff -ru $(GENERATED_API) "$$tmp/generated" || status=1; } && \
	if [ $$status -ne 0 ]; then \
		echo 'Contract drift: $(CONTRACT) or $(GENERATED_API) is not what the sources generate (diff above: - committed, + regenerated). Run make gen-types and commit the result; never edit these files by hand (ADR-006).' >&2; \
		exit 1; \
	fi && \
	echo 'The contract and the generated client are up to date.'

# The size budget of the production build (BG-77): `vite build`, then frontend/budgets.json
# against the gzipped initial JavaScript, the largest route chunk and the CSS. It takes
# seconds and gives the same sizes every time, so it is part of check.
size-frontend: ## Build the frontend and fail if its gzipped JavaScript or CSS is over frontend/budgets.json
	$(NPM) run build
	$(NPM) run size

check: lint typecheck test size-frontend validate-context check-types ## Everything CI runs; keep it green before every PR

# Lighthouse (BG-77): the pinned dev dependency of frontend/, on the production build that
# the app serves from memory, with a seeded guest. About 25 minutes: 10 pages, 2 form
# factors, 3 runs each, one after the other, because it is CPU-bound. Settings: LH_PAGES,
# LH_FORM_FACTORS, LH_RUNS, LH_PORT, LH_NO_FAIL=1 (frontend/README.md, "Quality budgets").
lighthouse: ## Lighthouse on every main page, mobile and desktop, median of 3: fails under 90 performance or 95 accessibility (about 25 minutes)
	$(NPM) run build
	$(NPM) run lighthouse

# The stack suite's specs against the production build, run here with no Docker: ARGS
# goes to Playwright, as in make e2e-prod ARGS="accessibility-sweep keyboard --project=chromium"
e2e-prod: ## Run stack specs here against the production build that the app serves, with no Docker (ARGS="accessibility-sweep --project=chromium")
	$(NPM) run build
	$(NPM) run e2e:prod -- $(ARGS)

# The whole stack suite with no Docker (BG-85): what `make e2e-stack` runs in containers,
# run here as processes, on the production build that the app serves. The build comes
# first; the script (frontend/scripts/e2e-native.ts) starts the app, in memory or on a
# scratch database of the PostgreSQL that E2E_DATABASE_URL names (with the fake Anthropic
# API and the operator's bridge, for the operator's specs), runs Playwright and stops what
# it started. It runs Chromium alone, which Playwright launches muted: headless WebKit and
# Firefox play the game's Web Audio sounds aloud, so E2E_PROJECTS=chromium,webkit (or all)
# opts in. ARGS goes to Playwright, as in:
# make e2e-native ARGS="keyboard --workers=2"
e2e-native: ## Run the stack suite here with no Docker, in Chromium (the one muted browser; E2E_PROJECTS=all adds WebKit and Firefox, which play sound aloud), in memory or (E2E_DATABASE_URL=...) on PostgreSQL with the operator's specs (ARGS passes Playwright options)
	$(NPM) run build
	$(NPM) run e2e:native -- $(ARGS)

# The README's two images (BG-79), made by the product itself: a Playwright spec plays a
# scripted guest against the production build with seeded dice and takes a screenshot at
# each step, another draws one position in the six themes, and docs/assets/compose.py
# (Pillow) turns them into docs/assets/readme-demo.webp and readme-themes.png. Native, in
# Chromium, no Docker and no video encoder. About a minute. It never runs in check, e2e or
# CI. ARGS names the steps: make readme-assets ARGS="compose"; README_SEED changes the dice.
readme-assets: ## Make the README's animated demo and strip of the themes with Playwright and Pillow, about a minute (never part of check or e2e)
	$(NPM) run build
	$(NPM) run readme-assets -- $(ARGS)

# Shareable clips of the recorded games (BG-89), made by the product itself: Python reads an
# arena record with the engine (backend/ai/scripts/clip_data.py), a Playwright spec draws each
# position on the app's real board in muted headless Chromium (frontend/e2e/clip/), Pillow lays
# out the 1080 x 1920 pictures with the models' comments as captions
# (backend/ai/scripts/compose_clip.py), and Playwright's own recorder films them to a WebM.
# Native, no Docker, no encoder, no LLM call, and nothing is uploaded. The files, in
# frontend/clips/<name>/ (git-ignored), are an animated WebP and a WebM; MP4 needs ffmpeg
# (the owner's install): see frontend/README.md. MOVES is a range of steps (the report's), as
# in MOVES=39-47; `uv run python backend/ai/scripts/clip_data.py RECORD --list` lists a
# record's games, and with --game N its steps. ID makes the candidates of
# .knowledge/03-ai/extras/shareable-clips/clips.json (IDS="a b" for several), make clips all.
# ARGS passes options: --width 540, --no-webm, --out.
CLIP_ARGS = $(if $(ID),--id "$(ID)") $(if $(RECORD),--record "$(RECORD)" --game "$(GAME)") \
	$(if $(MOVES),--steps "$(MOVES)") $(if $(NAME),--name "$(NAME)") $(if $(HOOK),--hook "$(HOOK)") \
	$(if $(VIEWER),--viewer "$(VIEWER)") $(if $(WIDTH),--width "$(WIDTH)") $(ARGS)

clip: ## Make a shareable clip of a recorded game: make clip RECORD=records/x.jsonl.gz GAME=2 [MOVES=39-47] [NAME= HOOK= VIEWER=], or ID=double-hit; about a minute (never part of check or e2e)
	$(NPM) run clip -- $(CLIP_ARGS)

clips: ## Make every candidate clip of the manifest (about a minute each; ARGS="--no-webm" skips the video)
	$(NPM) run clip -- --all $(ARGS)

clip-smoke: ## A short, low-resolution clip of a committed record, to see the whole pipeline work (about 20 seconds, no video)
	$(NPM) run clip -- --record .knowledge/03-ai/extras/llm-tournament-2026-12/records/s0-calibration/claude-opus-5-5-vs-random-001.jsonl.gz \
		--game 0 --steps 18-23 --name smoke --width 270 --no-webm

# Local corpora for the LLM players' retrieval (BG-90): every PDF in documents/ (the owner's
# copyrighted books; git-ignored, never committed) is read by a pinned one-off OCR tool that
# uv installs in its own environment (macOS only, no global install), then cut into sections in
# documents/derived/<book>/, which the arena reads with --strategy rag --strategy-corpus. It
# prints numbers only. ARGS passes options, as in: make book-corpus ARGS="--chunk-only".
.PHONY: book-corpus
book-corpus: ## OCR and cut every PDF in documents/ into a local strategy corpus (a few minutes; documents/ is never committed)
	nice -n 19 uv run python backend/ai/scripts/book_corpus.py build $(ARGS)

bench: ## Time the move generators on a fixed, seeded workload (never part of check)
	uv run python backend/engine/benchmarks/movegen_benchmark.py

# The landing page's hero replays this match (BG-76): two free built-in bots on the real
# server in memory, seeded dice, no paid model. ARGS passes options, as in:
# make record-landing ARGS="--check" (exit 1 if the committed file would change)
LANDING_MATCH := $(FRONTEND)/src/features/landing/landing-match.json

.PHONY: record-landing
record-landing: ## Record the landing page's hero match again, about half a minute (ARGS="--check" only compares)
	uv run python backend/server/scripts/record_landing_match.py --out $(LANDING_MATCH) $(ARGS)

# The nightly run of .github/workflows/e2e.yml runs make bench only: adding the search
# benchmark to it changes CI, which awaits the owner's approval (BG-48). It ends with
# the evaluators' speed, the TD network's among them, on batches of 300 (BG-53). ARGS
# passes options, as in: make bench-search ARGS="--games 60 --every 50"
bench-search: ## Time the 1- and 2-ply search and the evaluators on seeded game positions, a few minutes (never part of check)
	uv run python backend/ai/benchmarks/search_benchmark.py $(ARGS)

# The server benchmark (BG-75): the real server over loopback, a guest against the Random
# bot in each concurrent match with seeded dice, the commands' round trip, the throughput
# and the memory, a reconnect that catches up 200 events, and every rung of the ladder
# against its deadline. It runs on the in-memory store and, when BG_BENCH_DATABASE_URL
# names a database made for it (make db-up, make db-migrate), on PostgreSQL too. About
# five minutes. ARGS passes options, as in:
# make bench-server ARGS="--matches 10,25 --parts matches --json runs/server.json"
# The check makes a shorter run at the recorded load and compares it with
# backend/server/benchmarks/targets.json, with a tolerance, and exits 1 if a target
# fails. Neither is part of check, and no workflow runs them: adding one to the nightly
# run changes .github/workflows/e2e.yml, which awaits the owner's approval.
bench-server: ## Measure the server over loopback: command round trip, throughput, memory, a 200-event catch-up and the ladder against its deadlines, a few minutes (never part of check)
	uv run python backend/server/benchmarks/server_benchmark.py run $(ARGS)

bench-server-check: ## Run a short server benchmark and print its verdict on the recorded targets (about a minute in memory, a few with PostgreSQL; exits 1 if one fails)
	uv run python backend/server/benchmarks/server_benchmark.py check $(ARGS)

docs: ## Build the documentation site (warnings are errors)
	uv run --group docs sphinx-build -W --keep-going -b html docs $(DOCS_OUT)

docs-serve: docs ## Build the docs and serve them on http://localhost:8001
	uv run python -m http.server 8001 --directory $(DOCS_OUT)

# The development database with no Docker (BG-85): the PostgreSQL programs on the PATH
# (initdb, pg_ctl) run a server in .local/postgres, which git ignores, on 127.0.0.1:55440
# (BG_LOCAL_DB_PORT changes it), over TCP only, with trust for the local user. It is what
# db-up gives, without a container: db-migrate and make api work with its URL, and
# BG_TEST_DATABASE_URL points the PostgreSQL tests at it. The script only ever stops the
# server of its own data folder. A missing PostgreSQL gets a message that says how to
# install it (BG_PG_BIN names the folder of programs that are off the PATH).
LOCAL_POSTGRES := uv run python backend/server/scripts/local_postgres.py

.PHONY: db-local-up db-local-down db-local-url
db-local-up: ## Start a PostgreSQL on 127.0.0.1:55440 with no Docker (the PostgreSQL programs on the PATH; data in .local/postgres) and print its URLs
	@$(LOCAL_POSTGRES) up

db-local-down: ## Stop the PostgreSQL that db-local-up started; its data stays in .local/postgres
	@$(LOCAL_POSTGRES) down

db-local-url: ## Print the BG_DATABASE_URL of db-local-up's database, and nothing else, so that a shell can export it (use make -s)
	@$(LOCAL_POSTGRES) url

# The database is the Compose stack's `db` service: it has the stack's pinned image, its
# health check and its named volume, so what a developer builds survives `make db-down`
# and is the data `make docker-up` serves. `up --wait` returns once the health check
# passes. Only `db` starts, so nothing is built and the override's source mounts are
# unused.
.PHONY: db-up db-down db-migrate
db-up: ## Start the Compose stack's PostgreSQL 17 alone on 127.0.0.1:55432 (BG_DB_PORT changes it) and print its BG_DATABASE_URL
	docker compose up --detach --wait db
	@echo 'PostgreSQL is up. Point the server and the migrations at it with:'
	@echo '  export BG_DATABASE_URL=$(DB_URL)'

db-down: ## Stop the PostgreSQL that db-up started; its data volume stays (docker compose down --volumes deletes it)
	docker compose stop db

db-migrate: ## Apply the database migrations to BG_DATABASE_URL (refuses when it is unset)
	uv run backgammon-db upgrade head

# The Docker Compose stack (BG-29): compose.yaml, with compose.override.yaml merged in by
# Compose itself. The build downloads through a network that intercepts TLS when
# BG_BUILD_CA_FILE names its root certificate, which NODE_EXTRA_CA_CERTS does by default.
# COMPOSE_FILE=compose.yaml runs the production file alone. Nothing here deletes the
# database: it lives in the named volume db-data, which only `docker compose down
# --volumes` removes.
export BG_BUILD_CA_FILE ?= $(NODE_EXTRA_CA_CERTS)

.PHONY: docker-up docker-down docker-logs
docker-up: ## Build and start the Compose stack, and wait until it is healthy: the app at http://localhost:3000 (Vite, reload), the API on :8000
	docker compose up --build --detach --wait --remove-orphans
	@echo 'The stack is up: see make docker-logs, stop it with make docker-down.'

docker-down: ## Stop and remove the Compose stack's containers; the database's data volume stays
	docker compose down --remove-orphans

docker-logs: ## Follow the Compose stack's logs (the last 100 lines first)
	docker compose logs --follow --tail 100

# The observability profile (BG-74, ADR-018): Prometheus with the alert rules, and Grafana
# with one dashboard, on 127.0.0.1 only. It is a profile of compose.yaml, so `make
# docker-up` never starts it; this target starts the whole stack with it. Stopping it
# stops only the two services: the stack, the database and every data volume stay.
.PHONY: observability-up observability-down
observability-up: ## Start the Compose stack with Prometheus (http://localhost:9090) and Grafana (http://localhost:3300), and wait until they run
	docker compose --profile observability up --build --detach --wait --remove-orphans
	@echo 'The stack is up with its metrics: Prometheus on http://localhost:9090 (the alert rules at /alerts), Grafana on http://localhost:3300 (BG_PROMETHEUS_PORT and BG_GRAFANA_PORT change them). Stop them with make observability-down.'

observability-down: ## Stop Prometheus and Grafana; the rest of the stack and every data volume stay
	docker compose --profile observability stop prometheus grafana

validate-context: ## Validate the coding-standards packs in .claude/context, where they exist (needs xmllint)
	@if [ -f .claude/tools/context/validate_context.py ]; then \
		uv run python .claude/tools/context/validate_context.py; \
	else \
		echo 'No coding-standards packs in this checkout: they are not published (BG-94). Skipped.'; \
	fi

format-context: ## Rewrite the .claude/context XML files in canonical form, where they exist
	@if [ -f .claude/tools/context/validate_context.py ]; then \
		uv run python .claude/tools/context/validate_context.py --fix; \
	else \
		echo 'No coding-standards packs in this checkout: nothing to format.'; \
	fi

clean: ## Delete caches and build outputs (never source files)
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage htmlcov \
		docs/_build docs/knowledge $(FRONTEND)/dist $(FRONTEND)/coverage \
		$(FRONTEND)/playwright-report $(FRONTEND)/test-results
