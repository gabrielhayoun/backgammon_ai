# Daily Workflow

How work moves from an idea to a merged pull request: the `make` targets you use every day, the branch and commit conventions, the documentation-first process, the checklist before opening a pull request, and what CI runs on pull requests and at night.

## Make targets

The Makefile is the single entry point: CI and the git hooks call the same targets you do. `make help` lists them with a one-line description each.

| Target | What it does |
|---|---|
| `make help` | Lists the targets |
| `make setup` | Installs everything: `uv sync`, `npm ci` and the git hooks |
| `make dev` | Starts the frontend dev server on `http://localhost:3000`; it forwards `/api` and `/ws` to the API, so run `make api` beside it to play (see below) |
| `make api` | Runs the backend API on `http://localhost:8000`, with reload and the development settings (`BG_ENV=development`, `BG_COOKIE_SECURE=false`); its browsable documentation is at `/api/v1/docs`. It keeps its data in the database `BG_DATABASE_URL` names, or in memory without it |
| `make db-local-up` | Starts a PostgreSQL with no Docker, from the programs on your `PATH` (`initdb`, `pg_ctl`): its data in `.local/postgres` (git-ignored), on `127.0.0.1:55440` (`BG_LOCAL_DB_PORT` changes the port), over TCP only, with trust for the local user; prints the `BG_DATABASE_URL` and the `BG_TEST_DATABASE_URL` to export |
| `make db-local-url` | Prints the `BG_DATABASE_URL` of that database and nothing else: `export BG_DATABASE_URL="$(make -s db-local-url)"` |
| `make db-local-down` | Stops the server of `.local/postgres`, and no other; its data stays, and `make db-local-up` starts it again |
| `make db-up` | With Docker: starts the Compose stack's PostgreSQL 17 (`postgres:17.11`) alone, on `127.0.0.1:55432` (`BG_DB_PORT` changes the port), waits until it is healthy and prints the `BG_DATABASE_URL` to export |
| `make db-migrate` | Applies the database migrations to `BG_DATABASE_URL` (`backgammon-db upgrade head`), whichever of the two databases it names; it refuses when the variable is unset |
| `make db-down` | With Docker: stops the database `make db-up` started; its data stays in the volume, and `make db-up` starts it again |
| `make docker-up` | With Docker: builds the images and starts the Docker Compose stack, then waits until it is healthy: PostgreSQL, the migrations and the app, with Vite on `http://localhost:3000` (see "Running the stack in Docker") |
| `make docker-down` | Stops the stack and removes its containers; the database's data volume stays |
| `make docker-logs` | Follows the stack's logs, the last 100 lines first |
| `make observability-up` | Starts the stack with the optional Prometheus (`http://localhost:9090`, the alert rules) and Grafana (`http://localhost:3300`, one dashboard), on `127.0.0.1` only; `make observability-down` stops the two (see "Reading the Metrics") |
| `make test` | Runs all the unit tests, backend and frontend |
| `make test-backend` | Runs pytest with branch coverage, and fails under 90% overall or under 100% for the engine; the PostgreSQL tests run on the server `BG_TEST_DATABASE_URL` names, with no Docker, or in a container when it is unset, and skip when neither is there (see "The database and its tests") |
| `make test-properties` | Runs pytest at the `ci` Hypothesis profile (2,000 examples per property) without coverage; CI runs it after `make test-backend`. `PYTEST_ARGS` adds pytest arguments, such as one package's folder |
| `make test-frontend` | Runs Vitest with the coverage gates (`src/domain` at least 95%, `src/shared` at least 90% of lines and functions) |
| `make e2e` | Runs the Playwright browser suite on this machine, on Chromium, Firefox, WebKit and an iPhone profile; the visual comparisons are skipped there, with a message |
| `make e2e-native` | Builds the frontend, then runs the whole stack suite with no Docker: the app serves the production build, in memory or, with `E2E_DATABASE_URL`, on a scratch PostgreSQL database with the fake Anthropic API and the operator's bridge; in Chromium, the one browser that Playwright launches muted, plus the operator's specs when there is a database. `E2E_PROJECTS=chromium,webkit` (or `all`) adds the other browsers, which play the game's sounds aloud unless muted. `ARGS` goes to Playwright (`make e2e-native ARGS="keyboard --workers=2"`); it stops everything it started (see "The stack suite") |
| `make e2e-docker` | With Docker: builds the Linux image and runs the whole browser suite in it, visual comparisons included, then copies the report into `frontend/` |
| `make e2e-update` | Regenerates the changed and missing visual baselines in the Linux image and copies them into `frontend/e2e/__screenshots__/` |
| `make e2e-image` | Builds the Linux image alone: the official Playwright image at the exact `@playwright/test` version, with the frontend in it |
| `make e2e-docker-run`, `make e2e-update-run` | Like `make e2e-docker` and `make e2e-update`, without the build: they use the image already built. The E2E workflow builds it with its layer cache, then calls them |
| `make e2e-image-tag` | Prints the browser image's Playwright version and tag, and the app image's tag, as `name=value` lines; the E2E workflow builds the images from them |
| `make e2e-stack` | With Docker: builds the app image and the browser runner, then plays real games in the four browser profiles against the production image with PostgreSQL (`compose.e2e.yaml`), and copies the report into `frontend/stack-results/` (see "The stack suite") |
| `make e2e-stack-build`, `make e2e-stack-run` | The two halves of `make e2e-stack`: build the two images, and run the suite with them already built. The E2E workflow builds the images with its layer cache, then calls the second |
| `make e2e-prod` | The quick version of `make e2e-native`: runs the stack suite's specs on this machine, with no Docker, against the production build that the app serves from memory (`ARGS` goes to Playwright, as in `make e2e-prod ARGS="accessibility-sweep keyboard --project=chromium"`): the accessibility sweep and the keyboard specs run this way (BG-77) |
| `make size-frontend` | Builds the frontend and fails when its gzipped initial JavaScript, its largest route chunk or its CSS is over `frontend/budgets.json`; part of `make check`, about five seconds |
| `make lighthouse` | Builds the frontend, serves it from the app with a seeded guest and runs Lighthouse on the ten main pages, mobile and desktop, three runs each (about 25 minutes, one run at a time): it fails under 90 for performance or 95 for accessibility, and writes `frontend/lighthouse-reports/` (see the frontend's README, "Quality budgets") |
| `make readme-assets` | Makes the README's animated demo (`docs/assets/readme-demo.webp`) and strip of the six themes (`docs/assets/readme-themes.png`): a Playwright spec plays a scripted guest against the production build with seeded dice and takes a screenshot at each step, another draws one position in each preset, and Pillow composes the images (about a minute, native, no Docker and no encoder; see the frontend's README, "README assets") |
| `make clip` | Makes a short vertical clip of a recorded game for the owner to post (`make clip RECORD=... GAME=2 MOVES=39-48`, or `ID=double-hit` for one of the five candidates; `make clips` makes all): the engine reads the record, the app's real board is drawn in muted headless Chromium, Pillow lays out the 1080 × 1920 pictures with the model's comment as a caption, and Playwright's recorder films a WebM (about a minute a clip, native; see the page `03-ai/21-shareable-clips.md`) |
| `make lint` | Runs the linters and format checks: ruff, import-linter, deptry, ESLint and Prettier |
| `make format` | Formats and auto-fixes the Python and TypeScript code |
| `make typecheck` | Runs mypy in strict mode and the TypeScript compiler |
| `make gen-types` | Exports the wire contract to `contracts/openapi.json`, then regenerates the TypeScript client in `frontend/src/shared/api/generated/` from it |
| `make check-types` | Regenerates both into a temporary folder and fails, showing the difference, when the committed files differ; it never writes in the working tree |
| `make check` | Lint, type checks, tests, the frontend's size budget, context validation and `make check-types`; CI runs the same plus `make test-properties` |
| `make book-corpus` | OCRs and cuts every PDF in the git-ignored `documents/` folder (the owner's own books) into a local strategy corpus in `documents/derived/<book>/`, with a pinned one-off OCR tool that `uv` installs in its own environment (macOS only); it prints numbers only, takes a couple of minutes, and nothing it makes is ever committed; `ARGS="--chunk-only"` skips the OCR (BG-90) |
| `make bench` | Times the reference and the fast move generators on a fixed, seeded workload of random games and prints a table; never part of `make check` |
| `make bench-server` | Starts the real server over loopback and plays many matches at once against it (a guest against the Random bot, seeded dice, a fixed command mix), then times a 200-event reconnect and every rung of the bot ladder against its deadline; prints the commands' round trip, the throughput and the memory, on the in-memory store and, with `BG_BENCH_DATABASE_URL`, PostgreSQL; a few minutes, never part of `make check` (BG-75) |
| `make bench-server-check` | A short run at the recorded load, compared with `backend/server/benchmarks/targets.json` within a tolerance; prints a verdict per target and exits 1 if one fails; local only, no workflow runs it (BG-75) |
| `make docs` | Builds the Sphinx site, with warnings treated as errors |
| `make docs-serve` | Builds the site and serves it on `http://localhost:8001` |
| `make validate-context` | Validates the coding-standards packs in `.claude/context` where a checkout has them (needs xmllint); they are not published, and without them the target says so and passes |
| `make format-context` | Rewrites the `.claude/context` XML files in canonical form, where they exist |
| `make clean` | Deletes caches and build outputs, never source files |

The engine's Hypothesis properties run 100 examples each by default, which is enough for the coverage gates. `make test-properties` runs the 2,000 examples CI uses, without coverage tracing, which would roughly double their cost. Set `HYPOTHESIS_PROFILE=nightly` for 100,000, for example `HYPOTHESIS_PROFILE=nightly make test-properties PYTEST_ARGS=backend/protocol`: that is what the nightly run does, one package at a time, and the engine alone takes hours.

### Playing locally

The game runs on two servers, each in its own terminal so that their logs and reloads stay apart:

```bash
make api   # the API on http://localhost:8000, with reload and the development settings
make dev   # the frontend on http://localhost:3000
```

Open `http://localhost:3000`: the landing page, whose board replays a recorded game between two bots (see item 7). Press **Play a bot**, or **Play** in the header (`http://localhost:3000/play`), choose an opponent and a format, and press **Start the game**. **How to play:**

1. **Opponent.** The list is the server's catalogue of bots, from the weakest to the strongest, each with a line about how it plays and, when the offline ratings have one, its rating (relative, between the bots only). Choose one with the mouse or the arrow keys, or choose **Two players on this device (hot-seat)** to play both sides yourself. The first bot is chosen until you choose, and your last choice is remembered in this browser.
2. **Claude.** With `BG_ANTHROPIC_API_KEY` exported for `make api`, the kill switch off and the day's budget not spent, the catalogue also lists Claude's models, and a **Difficulty** (Easy, Medium, Hard) appears under the one you select. Without them nothing about Claude shows, and a match that Claude can no longer play falls back to the heuristic bot (see `.knowledge/03-ai/07-claude.md`).
3. **Scoring.** A match to 1 to 64 points, or a money game with or without the Jacoby rule.
4. **Play.** You are White. In the game room, roll, pick up a checker the board names `can move`, drop it on a place it names `highlighted`, and confirm; **Resign** offers the game at the level you choose. The legal moves are the server's: the page shows only what it allows.
5. **Watch the AIs play.** Open **Arena** in the header. Choose a bot for **White** and a bot for **Black** (any two, the same one twice included, a Claude model against TD-Gammon, or one Claude model against another when the catalogue lists them, each with its **Difficulty**), choose a format (a 1-point match takes about three minutes at the arena's pace of 1.5 s a decision), and press **Start the match**. The watch page shows the board, the score, the players and the moves as they are played, with nothing to press: you only watch. Matches that are playing, or finished lately, are listed under the form (**Watch**, **Replay**), so a second browser can watch the same match; a game that someone plays is private and cannot be watched. The arena starts nothing by itself, a match with a Claude model spends the daily budget like any other (`BG_CLAUDE_*`), and `BG_ARENA_MATCHES=0` turns it off.
6. **Compare the bots.** **Leaderboard** ranks the bots by their rating, with their points per game against PubEval and its 95% interval; click a column's name, or press Enter on it, to sort. The numbers are relative, between the bots only (see `.knowledge/03-ai/15-ratings.md`).

7. **The landing page.** `http://localhost:3000` opens on a page that says what the project is, with three ways in (**Play a bot**, **Watch the arena**, **See the leaderboard**) and links to the documentation and the repository. Its board replays, on a loop and in your theme, a recorded game between TD 2-ply and TD 0-ply; **Pause the replay** stops it (with reduced motion it waits as a still position until you press **Play the replay**). The recording is a file in the repository, so the page works with no API. To record it again, with the real server in memory, seeded dice and no paid model (about half a minute), run `make record-landing`; `make record-landing ARGS="--check"` only compares with the committed file, and `ARGS="--seed 3"` (or `--white`, `--black`, `--length`) records another match. Commit `frontend/src/features/landing/landing-match.json` when the board or the bots change; the command and the seed (2) are the script's defaults, in `backend/server/scripts/record_landing_match.py`.

8. **Read what a bot says.** Against a bot, or watching two, the room has a **Commentary** tab beside **Moves**: Claude's one-line comment on each play, the TD bots' own numbers after each play (`TD 2-ply: wins 61%, gammon 18%`), and a notice when a Claude seat falls back to the heuristic bot (the switch is off or the day's budget is spent), also said in words under the connection's status. Each line names the bot and its colour, its kind and its text; the tab opens first when a bot comments, and Moves stays first otherwise. Random, Heuristic, PubEval and Heuristic 1-ply say nothing, and their tab says so (the server's catalogue tells the page which bots talk, in `GET /api/v1/bots`'s `commentary`); hot-seat has no such tab. A screen reader hears new lines in a polite live region, at most once every few seconds; **Settings** has **Announce new commentary to screen readers** to turn that off. Lines come with the plays, so a page opened or reloaded mid-match lists only what is said after it; the **Replay** of the match (and of an arena match) shows each event's lines, marks the events that have some in its list, and follows the scrubber.

If the list of bots cannot load, the page says so and offers **Try again**; hot-seat still works. The frontend's dev server forwards `/api` and `/ws` to the API, so the page, its session cookie and its socket all stay on port 3000, the origin the API admits in development (`BG_ALLOWED_ORIGINS`). To reach an API elsewhere, set `BG_DEV_API_URL` for the dev server, such as `BG_DEV_API_URL=http://localhost:8001 make dev`.

Without `BG_DATABASE_URL` the API keeps guests and matches in memory, so restarting it, which `make api` does on every backend change, forgets them: an open game room then says that its match no longer exists, and a new game starts from the play page. With a database (`make db-local-up`, then `export BG_DATABASE_URL="$(make -s db-local-url)"` and `make db-migrate`) a match survives the restart and resumes with the same dice. `frontend/README.md` describes the routes, the session layer and the game room.

### Running the stack in Docker

`make docker-up` builds the images and starts the whole platform with Docker Compose, then waits until every health check passes. Open <http://localhost:3000>: it is Vite with hot reload, which forwards `/api` and `/ws` to the app, so the page, its session cookie and its socket stay on port 3000. The API's own port, <http://localhost:8000>, serves its documentation at `/api/v1/docs`. `make docker-logs` follows the logs, and `make docker-down` stops the stack.

| Service | What it is | Health check |
|---|---|---|
| `db` | `postgres:17.11`, its data in the named volume `backgammon-ai_db-data`; the development override publishes it on `127.0.0.1:55432` only, and `compose.yaml` alone publishes nothing | `pg_isready` |
| `migrate` | A one-shot job that runs `backgammon-db upgrade head` from the app's image, then exits; running it again changes nothing | none: it ends |
| `app` | One uvicorn worker that serves the API, the match sockets and, from the production image, the built single-page app, on `127.0.0.1:8000` | `GET /api/v1/health` |
| `web` | Vite's dev server, only in the development override | the page answers |

The `app` starts once the database is healthy and the migration has completed, and it keeps its guests, sessions and matches there: `docker compose restart app` loses nothing, and a match against a bot plays on by itself after it (BG-36, BG-37). Production refuses to start without `BG_DATABASE_URL`, which `compose.yaml` builds for the app from the password. There is no Redis: one process owns the match sessions and the event fan-out (ADR-005).

Two files make the stack. `compose.yaml` runs the production image: it mounts nothing from your machine, and its container is not root (user 10001), has a read-only file system and no Linux capabilities. `compose.override.yaml` is the development layer that Compose merges in by itself: it runs uvicorn with `--reload` and Vite, with `backend/` and the frontend's sources mounted read-only so that edits reach the containers. To run the production file alone, serving the built app itself on <http://localhost:8000>:

```bash
COMPOSE_FILE=compose.yaml make docker-up
```

Compose reads these variables from the environment, or from a git-ignored `.env` file beside `compose.yaml`. Each has a default for a developer's machine, and none ends up in an image:

| Variable | Default | What it does |
|---|---|---|
| `BG_PORT` | `8000` | The port the app is published on, on `127.0.0.1` only; change it when `make api` already uses 8000 |
| `BG_ENV`, `BG_COOKIE_SECURE` | `development`, `false` | The stack speaks plain HTTP, and a Secure session cookie would not stay in every browser. The image itself defaults to `production` with secure cookies, and production refuses an insecure cookie; behind TLS, set `BG_ENV=production BG_COOKIE_SECURE=true` |
| `BG_ALLOWED_ORIGINS` | the page of `BG_PORT`, and in development also port 3000 | The pages that may open a match's socket and change something with a guest's cookie (a `POST` of the REST API); a page whose origin is not listed cannot play. Scripts that send no `Origin`, such as `curl`, need no entry |
| `BG_DATABASE_PASSWORD` | `backgammon` | The database's password, for development only; the volume keeps the password it was created with |
| `BG_DB_PORT` | `55432` | The port the development override publishes the database on, on `127.0.0.1` only (`make db-up` and `make docker-up`); `make api` and `make db-migrate` reach it there |

Things to know:

- **Nothing is deleted for you.** `make docker-down` and `make db-down` keep the database's volume; `docker compose down --volumes` deletes it, with every match in it, and is the way to start over on an empty database.
- **Try the restart.** Start a match at <http://localhost:3000>, play a few moves, run `docker compose restart app`, reload the page: the match is where you left it, with the same dice.
- **A `.env` file.** None is needed: every variable above has a default. To change one for good, put `NAME=value` lines in a git-ignored `.env` beside `compose.yaml`.
- **The user and the file system.** `docker compose exec app id` shows `uid=10001(backgammon)`. Nothing writes to the image at run time; the bots' worker processes use a `/tmp` in memory.
- **A change to a lockfile or to the frontend's configuration** needs `make docker-up` again, which rebuilds the images (Vite's and uvicorn's reload cover the code).
- **A network that intercepts TLS.** The build downloads packages, so it needs your root certificate. The Makefile hands the file that `NODE_EXTRA_CA_CERTS` names to the build as a secret that no layer keeps; elsewhere it passes nothing. To use another file, set `BG_BUILD_CA_FILE`.
- **Ports.** The app (`BG_PORT`, 8000), Vite (3000) and the database (`BG_DB_PORT`, 55432) listen on `127.0.0.1` only. `make api` and `make dev` use the same ports as the app and Vite, so stop them first. A `make db-up` container from before BG-37, named `backgammon-ai-db`, holds port 55432 until `docker stop backgammon-ai-db` removes it.

### Browser tests and visual baselines

`make check` never starts a browser. The browser suite in `frontend/e2e/` runs against the dev server: in M1 it checks the dev-only board playground, which `make dev` serves at `http://localhost:3000/dev/playground` and which production builds leave out. The playground shows any board fixture in any theme preset, chosen in its URL (`?fixture=all&preset=midnight`, for example).

- **The first time**, install the browsers into your user cache: `npx --prefix frontend playwright install chromium firefox webkit`.
- **Day to day**, `make e2e` runs the functional and axe checks on the four profiles. Screenshots differ from one operating system to another, so the visual tests are skipped outside the Linux image.
- **To compare the screenshots**, run `make e2e-docker`. This is the one task that needs Docker, optional for everything else, since screenshots are compared only in one Linux image: the image is the official Playwright image at the exact `@playwright/test` version, run as `linux/amd64`, and the report comes back in `frontend/playwright-report/`.
- **After a deliberate change** to the board, a preset or a fixture, run `make e2e-update`, look at the changed PNGs in `frontend/e2e/__screenshots__/`, and commit them with the change. The target never deletes files; when the baseline inventory test lists unexpected files, delete those.
- **When Dependabot upgrades Playwright**, in a pull request of its own (the `playwright` group), the image gets new browsers and the screenshots may move: check out the Dependabot branch, run `make e2e-update`, look at the changed PNGs, commit them on that branch and push, then let the E2E job confirm before merging.
- **On pull requests**, CI runs the same suite in the same image; the "Continuous integration" section below says when, and how to read a failure.

`frontend/README.md` describes the specs, the baseline matrix and the determinism settings.

### The stack suite: real games in real browsers

The playground suite above checks the board alone. The stack suite (`frontend/e2e/stack/`, BG-30) plays the platform: a guest against the Random bot, a connection that drops in the middle of a turn, a command that reaches the server twice, a turn played with the keyboard alone, a hot-seat game, the bot picker (BG-68: the server's list in its order, a guest picks TD 0-ply by name and plays it, the choice survives a reload, hot-seat starts when the list cannot load), and axe on the game room. Since M3 it also follows what a guest keeps: a match in its history and a theme in its browser across a reload, a second browser that starts as a new guest, a finished match replayed to its final position (the snapshot the server keeps), and axe on the settings, the theme editor, the history and the replay. It runs on the same four profiles, against the production image with PostgreSQL, so the page, its API and its match socket come from one origin, as in production.

- **To run it, with no Docker**, `make e2e-native` (BG-85). It builds the frontend, then starts the app, which serves the production build as the image does, on a port the operating system gives (so nothing that already listens on your machine clashes), and runs Playwright on `playwright.stack.config.ts` in **Chromium alone**: Playwright launches Chromium muted, while headless WebKit (the iPhone profile is WebKit too) and Firefox play the game's Web Audio sounds aloud through your speakers. To run them anyway, opt in with `E2E_PROJECTS=chromium,webkit,mobile-safari,firefox` or `E2E_PROJECTS=all`; every browser context of the suites also starts with the app's sound preference off (below), but that is only checked in Chromium, so expect sound from the others until you have heard that it is quiet. It stops everything it started when it ends, by success, failure or Ctrl-C; each service's output is in `frontend/stack-results/native/<service>.log`, and the report and traces are in `frontend/stack-results/`. The app keeps its data in memory, so the specs that need the operator or the fake Claude skip, each saying so. `ARGS` goes to Playwright: `make e2e-native ARGS="keyboard --workers=2"`.
- **Quiet by default (BG-85).** Every Playwright context, in the stack config and in the playground's, starts with the stored sound preference off: `use.storageState` is `soundOff(baseURL)` of `frontend/e2e/support/sound.ts`, the `bg.preferences.v1` entry of `localStorage` that the app reads at start with `sound: false`, set once when the context starts, so a page that changes a preference and reloads keeps it, and contexts made by hand with `browser.newContext()` get it too. A spec that tests the sound opts back in with `test.use({ storageState: soundOn(baseURL) })`; a spec that stores its own preferences writes `sound: false` into them (the accessibility sweep does). `e2e/stack/sound.spec.ts` checks it through the settings page.
- **With a database, the whole suite.** `E2E_DATABASE_URL` is the URL of the maintenance database of a PostgreSQL server that runs already, such as the one `make db-local-up` prints for the tests: `E2E_DATABASE_URL=$BG_TEST_DATABASE_URL make e2e-native`. The run makes a database of its own on that server (`bg_e2e_<process>_<random>`), migrated, so every run starts empty as `compose.e2e.yaml`'s does, and drops it at the end; no other database is touched. The app then runs on it, with the settings that `compose.e2e.yaml` gives the app: the fake Anthropic API and the operator's bridge start beside it on free ports, with a dummy key, a budget of 2 dollars and the arena's short pace, so the Claude specs, the operator project and UAT-24 run too (the operator project runs alone, after the browsers, with `--no-deps`: it depends on every profile, and Playwright would otherwise start the browsers you left out). Nothing of your environment (`BG_*`, a real key) reaches the stack, and no model is ever called. The URL is passed in the environment and never printed.
- **With Docker (optional)**, `make e2e-stack`. It builds the app image (`backgammon-ai-app:e2e`) and the runner (the playground suite's Linux image), starts `compose.e2e.yaml` laid over `compose.yaml` (an empty database in memory, no port on your machine), runs the browsers in a container that shares the app's network, copies the report and the traces of failures into `frontend/stack-results/` and removes the stack, whatever the result. Open the report with `npx --prefix frontend playwright show-report frontend/stack-results/report`. It needs Docker Compose 2.24.4 or later.
- **Two checkouts at once**: `E2E_STACK_PROJECT`, `E2E_APP_IMAGE` and `E2E_IMAGE` name the Compose project and the two images; change them so that checkouts never share containers or tags (`make e2e-stack E2E_STACK_PROJECT=bg-e2e-other`).
- **Against a stack that is already running**, for a quick loop: start it (`make docker-up`) and run `E2E_BASE_URL=http://localhost:3000 npm --prefix frontend run e2e:stack`, which uses the browsers installed on this machine. Add `-- --project=chromium` or a spec's name to narrow it. On macOS, Playwright's Firefox may not start; the Linux image is the reference.
- **Any dice.** The Random bot's dice, and yours, are the server's random dice. The specs never assume a roll: they play the first checker the board names `can move` onto the first place it names `highlighted`, and they resign to end a game early (the Random bot accepts a resignation worth as much as it could still win). The whole 5-point match against Random (about two hundred turns of the guest, several minutes) is `full-match.spec.ts`, which runs only when asked: `E2E_FULL_MATCH=1 make e2e-native ARGS="full-match"` (BG-81, UAT-04; the one `E2E_` variable of your shell that the runner passes on); it checks that the winner has at least 5 points, the loser fewer, and the score line agrees.
- **Claude and the operator, at no cost (M5, BG-72).** The suite also proves the milestone's journeys: a guest picks the Heuristic bot and plays a match of one point to its end; the picker shows the ladder in its order; Claude is in the picker, plays with its comments in the Commentary panel and leaves a usage row; the arena can be watched from a second browser, whose hand-sent command is refused; the leaderboard shows each bot's rating and its points per game against PubEval with the interval; a finished match's replay shows the chart and the commentary; and axe finds nothing on the picker, the arena pages, the leaderboard and the replay. Claude is never real here. `compose.e2e.yaml` starts a **fake Anthropic API** (`frontend/e2e/fake-anthropic/server.ts`, run from the runner's image) and gives the app a dummy key and the Anthropic SDK's own base-URL variable (`ANTHROPIC_BASE_URL`), so Claude chooses the first legal play with a scripted one-line comment and nothing is billed; no server code knows about it. It also starts the **operator's bridge** (`backend/server/scripts/e2e_operator.py`, run in the app's image on the stack's database), through which the specs run the real `backgammon-bots` command, since the runner has no Python. Both share the app's network and publish nothing.
- **The operator project.** `backgammon-bots llm off`, and a spent daily budget, hide Claude from every guest, and a spent budget stays spent until the next UTC day, so those specs (`frontend/e2e/stack/operator/`) are one Chromium project that starts after the four browser profiles have finished. It checks that Claude leaves a fresh picker and the running match goes on with the heuristic bot and the notice; that a picker opened before the switch gets a refusal on Start, updates its list and starts a match with another bot on the retry; that a heavy call (the fake reports millions of tokens) spends the budget and has the same effect; and UAT-24, a bot token issued on the command line, used for the bot's first move over the Bot API and refused at once after `revoke`. The stack's budget is 2 dollars (`BG_LLM_DAILY_BUDGET_USD`), the arena's pace 0.3 seconds a decision and its room 8 exhibitions at once, so that the profiles do not wait for one another.
- **By hand, without Docker.** What `make e2e-native` does can be done piece by piece, to debug one part: a PostgreSQL database migrated with `make db-migrate`, the fake (`node frontend/e2e/fake-anthropic/server.ts`), the bridge (`uv run python backend/server/scripts/e2e_operator.py`, with `BG_DATABASE_URL`), the API with a dummy `BG_ANTHROPIC_API_KEY` and `ANTHROPIC_BASE_URL=http://127.0.0.1:8272`, and Vite; then `npm --prefix frontend run e2e:stack` with `E2E_BASE_URL`, `E2E_FAKE_ANTHROPIC_URL` and `E2E_OPERATOR_URL` set (the frontend's README lists every variable). Start the stack on a fresh database for each run of the operator project, since a spent budget stays spent. `E2E_SDK_BOT` (the SDK's example bot's command) makes UAT-24 run the example bot too. Never put a real key in any of it.
- **A restart is not in the suite.** `docker compose restart app` mid-match (M3's UAT-15) is a recorded manual run: the browsers' container shares the app container's network, which a restart replaces, and no container may mount the Docker socket. To repeat it by hand, run `make docker-up`, start a match against Random at <http://localhost:3000>, roll, run `docker compose restart app` and watch the board resync with the same dice and the same legal moves. The server's own restart tests (`backend/server/tests/test_restart.py`) run in `make check`, and the stack suite's reload and reconnect specs cover the browser's half.
- **Limits.** The stack lifts BG-52's limit of 120 new guests an hour per address (`BG_GUEST_SESSIONS_PER_HOUR` in `compose.e2e.yaml`), since every test is a new guest.
- **When a test fails**, open its trace (`npx playwright show-trace frontend/stack-results/traces/<test>/trace.zip`): it shows each step, the page and the network. The relay in `e2e/support/match-socket.ts` records every WebSocket frame of the test.

### The wire contract and the generated client

The Pydantic models of `backgammon_protocol` are the only definition of what crosses the network (ADR-006). Two generated artefacts carry them to TypeScript, and both are committed and never edited by hand:

- `contracts/openapi.json`: the REST API's OpenAPI document with every schema of the wire protocol, the WebSocket unions included, written by the server's `export-contracts` command;
- `frontend/src/shared/api/generated/`: the typed SDK, the Zod schemas and the TanStack Query options, written from that document by `@hey-api/openapi-ts`, pinned exactly in `frontend/package.json` and configured in `frontend/openapi-ts.config.ts`.

How to work with them:

- **After changing a protocol model, a REST route or the generator's configuration**, run `make gen-types`, look at the diff of both artefacts, and commit them with the change. A second run changes nothing.
- **Before a pull request**, `make check-types` (part of `make check`) confirms that the committed files are what the sources generate. The backend's tests also fail when `contracts/openapi.json` is out of date.
- **In CI**, the "Contract drift" job runs `make check-types` whenever the protocol, the server, `contracts/`, the generator's configuration or pin, the generated files or `uv.lock` change, and `ci-ok` needs it. A red job shows the difference; run `make gen-types` and commit.
- **When Dependabot upgrades `@hey-api/openapi-ts`**, the job fails on its pull request: check out its branch, run `make gen-types`, review the regenerated client and commit it there.

### The database and its tests

From M3 the server can keep its data in PostgreSQL (`ADR-009-persistence-and-contract-tests.md` in `.knowledge/artifacts/architecture/`). The adapters live in `backend/server/src/backgammon_server/infrastructure/postgres/`, with the Alembic migrations in its `migrations/` folder.

- **The tests.** The repository contract suite runs against the in-memory store and against PostgreSQL, and a few more tests (migrations, races, stored rows) need PostgreSQL too. They need a PostgreSQL server, and find one in this order (BG-85):
  1. **A server that runs already, with no Docker.** `BG_TEST_DATABASE_URL` is the URL of the *maintenance* database of that server (`postgresql://backgammon@127.0.0.1:55440/postgres` for `make db-local-up`; Homebrew's, a distribution's or any other works if the user may create databases). The tests create their databases on it: a template migrated once, named `bg_test_<process id>_template`, and a copy per test, `bg_test_<process id>_<n>`, dropped after the test. When the session ends the template and any database left over are dropped too. Nothing else on the server is ever created, dropped or read: the names are the guard (`backend/server/scripts/scratch_database.py` refuses any other), and two runs on one server never meet. A URL that cannot be used (the server is down, the user is refused) *fails* the test, in or out of CI, and never skips: you asked for that server. The URL is a secret, and no message shows its password.
  2. **A container**, when the variable is unset: `postgres:17.11` with testcontainers, one container per test run, started by the first test that needs it, and a fresh database per test. CI uses this.
  3. **Neither:** the tests are skipped, each saying why and how to run them; when `CI` is set, as on GitHub's runners, they fail instead, so CI never stops testing PostgreSQL unnoticed.

  ```bash
  make db-local-up
  export BG_TEST_DATABASE_URL=postgresql://backgammon@127.0.0.1:55440/postgres
  make test-backend     # the PostgreSQL tests and the MCP server's acceptance test run, with no Docker
  ```

  The MCP server's acceptance test (`sdk/mcp/tests/test_acceptance.py`) uses the same helper, so the variable serves it too. Your server's version may differ from CI's `postgres:17.11`: CI's container is the reference, and a pass on yours is a good sign and not the proof.
- **No socket in a container, when there is one.** testcontainers' reaper (Ryuk) would mount the Docker socket, so it stays off: the Makefile exports `TESTCONTAINERS_RYUK_DISABLED=true`, the tests turn it off themselves, and the test run stops its container. A run killed before its end leaves a container labelled `backgammon-ai.tests`: `docker ps --filter label=backgammon-ai.tests` shows it, and `docker stop` removes it.
- **A database to try things on, with no Docker.** `make db-local-up` runs a PostgreSQL from the programs on your `PATH` (`initdb` and `pg_ctl`; if they are missing, it says how to install them, and `BG_PG_BIN` names a folder that is off the `PATH`). The data folder is `.local/postgres`, which git ignores, so each checkout and worktree has its own; the server listens on `127.0.0.1:55440` only (`BG_LOCAL_DB_PORT` changes the port), over TCP with no Unix socket (a socket's path may not fit in 103 bytes), and trusts the local user `backgammon`: there is no password. `make db-local-url` prints `postgresql://backgammon@127.0.0.1:55440/backgammon`, `make db-migrate` migrates it, `make db-local-down` stops it, and its data stays (delete `.local/postgres` to start over). It stops the server of its own folder and no other, so a PostgreSQL that runs on another port is never touched.
- **A database to try things on, with Docker.** `make db-up` starts the stack's `db` service alone on `127.0.0.1:55432` and prints the URL to export as `BG_DATABASE_URL`; `make db-migrate` migrates it; `docker compose exec db psql -U backgammon` opens a shell on it; `make db-down` stops it. Its data stays in the same volume `make docker-up` uses, so what you build here is what the stack serves; `docker compose down --volumes` starts over. The printed URL carries the default password; if you changed `BG_DATABASE_PASSWORD`, export it in the shell too, since `make` does not read `.env`.
- **Running the server on it.** With `BG_DATABASE_URL` exported in the shell, `make db-migrate` then `make api` serve over that database: matches, guests and sessions survive a restart, and a match against a bot plays on by itself after one (BG-36). Without the variable, a development server (`make api` sets `BG_ENV=development`) keeps everything in memory and says so at startup, while a production one (`BG_ENV` unset or `production`, as in the Docker image) refuses to start with a `SettingsError` that names `BG_DATABASE_URL` (BG-37). A server whose database does not answer, or is not migrated, refuses to start; one whose database stops answering answers 503 on `GET /api/v1/health`.

  ```bash
  make db-local-up
  export BG_DATABASE_URL="$(make -s db-local-url)"
  make db-migrate
  make api
  ```

  With Docker's database instead: `make db-up`, then `export BG_DATABASE_URL=postgresql://backgammon:backgammon@127.0.0.1:55432/backgammon`.
- **Bots for it.** On the same database, `uv run backgammon-bots create "Sparring Partner"` registers an outside bot, `issue <id>` prints its Bearer token once, `list` shows the bots with their token prefixes and `revoke <prefix>` cuts a token off at once (BG-49). The command refuses without `BG_DATABASE_URL`: a server in memory has no tokens, and nothing but this command issues them. The protocol chapter's bot tokens page is the guide.
- **Guests that never played.** On the same database, `uv run backgammon-guests clean-up` removes the guests that never started a match and whose sessions expired more than `BG_GUEST_RETENTION_DAYS` (30) ago, with their sessions, and prints how many; a guest with a match is never removed (BG-52). In Compose: `docker compose run --rm app backgammon-guests clean-up`. A session lasts `BG_SESSION_LIFETIME_DAYS` (30) and slides while a guest keeps coming back (`BG_SESSION_RENEWAL_HOURS`, 24); one address may create `BG_GUEST_SESSIONS_PER_HOUR` (120) guests an hour, which matters to a script that makes many.
- **A new migration.** Change the tables in `infrastructure/postgres/tables.py`, then write a revision: `uv run backgammon-db revision -m "add the history" --rev-id 0002` writes it from the template, and `--autogenerate`, against a migrated `make db-up` database, fills in what changed. A test checks that the migrated schema and the tables agree. Stored events are never rewritten: an event whose shape changes gets a new schema version in the storage codec, and an upcaster.

## Branches

Always branch from an up-to-date `main`, and name the branch `<prefix>/BG-<n>-<slug>`: the prefix says what kind of change it is, `BG-<n>` is the ticket, and the slug is a few lowercase words joined by hyphens.

| Prefix | Use it for |
|---|---|
| `ft/` | A feature |
| `fix/` | A bug fix |
| `rf/` | A refactor that changes no behaviour |
| `doc/` | Documentation only |
| `test/` | Tests only |
| `conf/` | Tooling, configuration and CI |

Examples: `ft/BG-12-move-generator`, `conf/BG-1-foundations`. Tickets are defined in the blueprint's ticket files under `.knowledge/artifacts/blueprints/`, and are tracked as GitHub Issues once those are enabled.

## Commits

Commit messages follow Conventional Commits, and the commit-msg hook checks them. The types in use are `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci` and `build`; an optional scope names the area.

```text
feat(engine): generate the legal-move graph
fix(frontend): keep the selected checker after an undo
docs(adr): record the real-time protocol
```

## From idea to code

Work is documented before it is built:

```text
/prd → /blueprint → /blueprint-to-tickets → /spec → /plan → /implement
```

`/adr` can run at any point, whenever a decision affects more than one ticket.

| Step | Produces | Where |
|---|---|---|
| `/prd` | The product requirements: goals, users, scope, success metrics | `.knowledge/artifacts/requirements/` |
| `/blueprint` | The high-level technical design, split into phases | `.knowledge/artifacts/blueprints/{id}--{name}/blueprint.md` |
| `/blueprint-to-tickets` | Epics and `BG-<n>` tickets | A `tickets/` folder next to the blueprint |
| `/spec` | A ticket specification with labelled requirements and a test strategy | `.knowledge/artifacts/tickets/BG-<n>/spec.md` |
| `/plan` | A test-first implementation plan with ordered steps | `.knowledge/artifacts/tickets/BG-<n>/plan.md` |
| `/implement` | The code and its tests, one plan step at a time, tests first | The code base |
| `/adr` | One architecture decision | `.knowledge/artifacts/architecture/ADR-<NNN>-<slug>.md` |

The PRD and the blueprint cover the whole platform, so daily work usually starts at `/spec` for a ticket. Specs, plans and pull requests cite coding standards by ID (Y/Z, PY/PZ, TY/TZ), from the author's catalogue. The skills and the catalogue are not published with the repository: a checkout that has them keeps them in `.claude/skills/` and `.claude/context/`.

## Before opening a pull request

1. `make check` is green. It is the same gate CI runs under the required `ci-ok` check.
2. The tests came first and cover the change; the coverage gates are part of `make test`.
3. If you changed documentation, an ADR or a page under `.knowledge/` that the site copies, `make docs` passes.
4. If you changed the board, a theme preset, a fixture or the playground, `make e2e-docker` passes, with any baselines you updated (`make e2e-update`) in the pull request. If you changed what a player does in the game room, the match socket or the server's play, `make e2e-native` passes (or `make e2e-stack`, if you have Docker). The baselines are the one thing that needs Docker, since screenshots are compared only in the Linux image. The E2E check runs both suites on the pull request, in containers.
5. From M2: if you changed `backgammon_protocol`, you ran `make gen-types` and committed the regenerated files.
6. A new cross-cutting decision has its ADR, and the knowledge pages and their indexes are up to date.
7. The pull request uses the template, links its ticket, and cites the standard IDs it relies on.
8. Changes to CI workflows or build pipelines have the maintainer's approval.

## Continuous integration

GitHub Actions runs two workflows on pull requests, and both call the same `make` targets you do.

| Workflow | Runs on | What it runs | Required |
|---|---|---|---|
| `ci.yml` | Every pull request and every push to `main`; each job only when its files changed (`contracts/` counts for both the backend and the frontend) | Backend: lint, types, the tests with coverage, then `make test-properties`. Frontend: lint, types, the tests with coverage, the build. Agent context: `make validate-context` | Yes: the `ci-ok` check |
| `e2e.yml` | Pull requests that change `frontend/` (Markdown aside), `contracts/fixtures/`, the server's or the protocol's code (`backend/server/src/`, `backend/protocol/src/`), the stack's files (`Dockerfile`, `.dockerignore`, `compose.yaml`, `compose.e2e.yaml`), the `Makefile` or the workflow; the nightly run | The browser suite in the Linux image, then the stack suite against the production image; at night, also the properties at 100,000 examples and the benchmark | Not yet |

### The browser suite on pull requests

The E2E job builds the Linux image and the app image once each, reusing the layers cached by earlier runs, then runs `make e2e-docker-run`: the whole playground suite in the image, screenshots included, as `make e2e-docker` does on your machine (four workers and one retry, since the image sets `CI`). It then runs `make e2e-stack-run`, the stack suite, even when the first suite failed, so that one run shows both reports. Expect about 15 to 35 minutes, the cold build of the app image included. Pull requests that change none of its paths do not start it, so they spend no minutes on it. The check is not required yet, since it must first prove itself on GitHub's runners (the BG-18 spec, Q010, says when it should be), but a red run blocks the merge by convention.

### Reading a failed browser run

1. Open the failed run from the pull request's checks. The end of the "Browser suite" log lists the failed tests, and the flaky ones: tests that failed once and passed on their retry, which leave the run green.
2. Download the `playwright-report` artefact from the run's page, or with `gh run download <run-id> -n playwright-report -D <folder>`. It holds the playground suite's HTML report and raw `test-results`, and the stack suite's `stack-results` (its `report` and `traces`); it is kept for 7 days.
3. Open the report: `cd frontend && npx playwright show-report <folder>/playwright-report` (or `<folder>/stack-results/report`). Each failure shows its error and its trace; a screenshot failure also shows the expected, actual and diff images.
4. If the difference is the change you meant, regenerate the baselines (`make e2e-update`), look at them and commit them in the pull request. Otherwise, fix the code.

### The nightly run

The nightly run of `e2e.yml` runs the browser suite, `make test-properties` at `HYPOTHESIS_PROFILE=nightly` (100,000 examples per property, one job per backend package, each listing its 20 slowest tests) and `make bench`, whose table it adds to the run's summary and keeps as the `movegen-benchmark` artefact for 90 days.

- **By hand:** Actions → E2E → Run workflow, or `gh workflow run e2e.yml`; add `--ref <branch>` to run another branch. A manual run always runs.
- **On the schedule:** every night at 02:37 UTC, only while the repository variable `NIGHTLY_ENABLED` is `true`. Set it in Settings → Secrets and variables → Actions → Variables, or with `gh variable set NIGHTLY_ENABLED --body true`; delete it (`gh variable delete NIGHTLY_ENABLED`) to stop. Until then, each scheduled run skips every job and costs nothing.
- **What it costs:** about 2 to 3 hours of runner time per run, most of it the engine's properties. The repository is public, so GitHub's standard runners run it for free. Actions are switched off for now (since 2026-12-25, when the repository was private and its free minutes ran out), so turn them back on before setting the schedule. GitHub disables the schedule of a public repository after 60 days without activity.
- **Approval:** turning Actions on, starting the run by hand and setting the variable are the maintainer's decisions.

### Baselines from a runner

`make e2e-update` renders the baselines in the Linux image on your machine, under emulation on an Apple Silicon Mac. If GitHub's runners ever render them differently, run the workflow by hand with the `task` input set to `baselines` (`gh workflow run e2e.yml --ref <branch> -f task=baselines`): it renders them on a runner and keeps them as the `visual-baselines` artefact for 7 days. Download it, copy its folders over `frontend/e2e/__screenshots__/`, look at the changed PNGs and commit them.
