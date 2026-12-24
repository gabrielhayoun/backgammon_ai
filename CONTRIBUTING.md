# Contributing

Thanks for your interest! This project is also a portfolio piece, so the bar for clarity and tests is high. The rules below keep it that way.

## Set up

Follow the setup page in `.knowledge/00-getting-started/`. In short: install uv, Node 24 LTS and GNU make, then run:

```bash
make setup   # Python + Node dependencies and the git hooks
make check   # lint, type checks, tests and context validation
```

## How work flows

1. **Every change starts from a ticket** (`BG-<n>`). Larger features go through the repo's documentation-first process:
   - `/prd` → `/blueprint` → `/blueprint-to-tickets` → `/spec` → `/plan` → `/implement`;
   - `/adr` for any architectural decision.
   The skills live in `.claude/skills/`. Their outputs live in `.knowledge/artifacts/`.
2. **Branch from an up-to-date `main`.** Name the branch `<prefix>/BG-<n>-<slug>`, with a prefix from `ft/`, `fix/`, `rf/`, `doc/`, `test/` or `conf/`.
3. **Write the test first** (TDD), then the code.
4. **Use Conventional Commits** (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `ci:`, `build:`). The commit-msg hook checks the format.
5. **Open a PR with the template.** `make check` must be green. CI runs the same checks.

## Continuous integration

Two workflows check pull requests, both through the same `make` targets you run. The daily-workflow page in `.knowledge/00-getting-started/` has the details.

- **`ci.yml`** runs the jobs whose files changed (backend, frontend, agent context): the checks of `make check`, plus `make test-properties`. Its `ci-ok` check is the one a pull request needs to merge.
- **`e2e.yml`** runs the browser suite in its Linux image (`make e2e-docker-run`), then the stack suite, real games against the production image with PostgreSQL (`make e2e-stack-run`), when a pull request changes `frontend/` (Markdown aside), `contracts/fixtures/`, `backend/server/src/`, `backend/protocol/src/`, `Dockerfile`, `.dockerignore`, `compose.yaml`, `compose.e2e.yaml`, the `Makefile` or the workflow itself. It is not a required check yet, but a red run blocks the merge all the same.

### When the browser suite fails

1. The end of the job's log lists the failed tests, and the flaky ones (passed on their retry, which leaves the run green).
2. The run keeps a `playwright-report` artefact for 7 days: the HTML report, with each failure's error, screenshots, diff and trace, and the raw `test-results`. Download it from the run's page, or with `gh run download <run-id> -n playwright-report -D <folder>`.
3. Open it: `cd frontend && npx playwright show-report <folder>/playwright-report`.
4. If the difference is the change you meant (the board, a preset or a fixture looks different on purpose), regenerate the baselines with `make e2e-update`, look at the changed PNGs and commit them in the same pull request. Otherwise, fix the code.

### Playwright upgrades

Dependabot proposes `@playwright/test` in a pull request of its own, 14 days after the release (every update waits that long). A new version brings new browsers into the image, so screenshots may move:

1. Check out the Dependabot branch.
2. Run `make e2e-update` and look at the changed baselines.
3. Commit them on that branch and push.
4. Let the E2E job confirm, then merge.

### The nightly run

`e2e.yml` also has a nightly run: the browser suite, the Python properties at 100,000 examples (one job per backend package) and the move-generation benchmark, whose table it keeps for 90 days.

- **By hand:** Actions → E2E → Run workflow, or `gh workflow run e2e.yml` (`--ref <branch>` for another branch).
- **Every night at 02:37 UTC,** but only once the repository variable `NIGHTLY_ENABLED` is `true` (`gh variable set NIGHTLY_ENABLED --body true`; delete it to stop).
- **Mind the cost.** One run takes about 2 to 3 hours of runner time. On this private repository, a month of nights would need about twice the free plan's 2,000 minutes, and without a payment method GitHub blocks Actions, `ci.yml` included, once they are used up. Public repositories run it for free: turn the schedule on when the repository goes public. Starting the run by hand and setting the variable need the maintainer's approval.

## Standards

- **Python:** ruff (88 columns), mypy `--strict`, and reStructuredText docstrings on every public module, class and function.
- **TypeScript:** strict mode, ESLint with no warnings, and Prettier.
- **Architecture:** package and layer boundaries are enforced by import-linter and eslint-plugin-boundaries. If a contract fails, the design needs another look, not an exception.
- **Rule IDs:** coding-standard IDs (Y/Z, PY/PZ, TY/TZ) are cited in specs, plans and reviews. The catalogue starts at `.claude/context/coding-standards.md`.

## Security

See `SECURITY.md`. Never commit secrets, real or fake-looking.
