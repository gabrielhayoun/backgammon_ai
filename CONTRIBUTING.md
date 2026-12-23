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

## Standards

- **Python:** ruff (88 columns), mypy `--strict`, and reStructuredText docstrings on every public module, class and function.
- **TypeScript:** strict mode, ESLint with no warnings, and Prettier.
- **Architecture:** package and layer boundaries are enforced by import-linter and eslint-plugin-boundaries. If a contract fails, the design needs another look, not an exception.
- **Rule IDs:** coding-standard IDs (Y/Z, PY/PZ, TY/TZ) are cited in specs, plans and reviews. The catalogue starts at `.claude/context/coding-standards.md`.

## Security

See `SECURITY.md`. Never commit secrets, real or fake-looking.
