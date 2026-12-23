# ADR-001: Toolchain and workspace

**Status**: Accepted

**Date**: 2026-12-23

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-002](ADR-002-layering-and-package-boundaries.md) (the boundaries this layout makes physical), [ADR-006](ADR-006-contract-codegen.md) (the bridge between the Python and TypeScript halves)

**Related Specs/Plans**: `.knowledge/artifacts/requirements/backgammon-platform-prd.md`, `.knowledge/artifacts/blueprints/bg-platform--backgammon-platform/blueprint.md`

## Context

The repository started from an ML-forecasting template whose tooling contradicted itself:

- `pyproject.toml` used Poetry while `AGENTS.md` and CI used uv, so the documented `uv sync --extra dev` could not work;
- the line length was 88, 100 or 120 depending on the file, and the Python version was `^3.11` in one place and 3.13 in another;
- a Pages workflow built a `docs/` folder that did not exist, and the agent rules named make targets that did not exist either.

The platform that replaces it has two halves. The Python half is several packages with strict rules about who may import whom: a pure rules engine, the wire protocol, the AI, offline training and the server, and later a bot SDK and an MCP server. The TypeScript half is one React application. One developer and several coding agents work on both, so there must be one obvious way to install, check and build everything, and it must behave the same on a laptop and in CI. The project is also a portfolio piece, so the toolchain is part of what it shows.

## Decision

Use one toolchain per language, pinned by lockfiles and driven by one Makefile.

1. **Python: a uv workspace of small packages.**
   - The root `pyproject.toml` is a virtual root. It declares the workspace members (`backend/*` now, `sdk/*` once the SDK packages arrive) and the shared tool configuration, and it is not a package itself.
   - Each package (`backend/engine`, `backend/protocol`, `backend/ai`, `backend/training`, `backend/server`, later `sdk/python` and `sdk/mcp`) has its own `pyproject.toml`, a `src/` layout and a `tests/` folder, and declares only the dependencies it uses.
   - Python 3.13 is pinned in `.python-version`, and uv installs it when it is missing. One `uv.lock` pins the whole workspace, and a `dev` dependency group means a plain `uv sync` installs every package and every tool.
2. **Frontend: npm.** Node 24 LTS is pinned in `.node-version`. Dependencies use exact versions, `frontend/package-lock.json` is committed, and installs use `npm ci`.
3. **Quality tools, with 88 columns everywhere.**
   - Python: ruff for linting and formatting; mypy in strict mode (with the Pydantic plugin once the protocol package exists); import-linter for the layer and purity contracts; deptry, so that each package declares exactly what it imports; pytest with Hypothesis.
   - TypeScript: ESLint with a flat config (typescript-eslint strict type-checked rules, React hooks, jsx-a11y, boundaries) and no warnings allowed; Prettier; `tsc` in strict mode; Vitest.
4. **pre-commit with local hooks only.** Every hook is a `repo: local` hook that runs a tool already pinned by `uv.lock` or `frontend/package-lock.json`: file hygiene, ruff, mypy, the import contracts, ESLint and Prettier, `tsc`, context validation, and a Conventional Commits check on the commit message. Nothing is fetched from git URLs.
5. **The Makefile is the single entry point.** People, agents, git hooks and CI all call the same targets (`make setup`, `make check`, `make docs` and so on). It stays compatible with GNU Make 3.81, the version macOS ships.
6. **Documentation: Sphinx** with MyST Markdown, sphinx-autoapi (which renders the reStructuredText docstrings), Furo and Mermaid, built with warnings as errors. The architecture overview, the ADRs and the getting-started chapter are copied from `.knowledge/` at build time, so each page has a single source.

## Rationale

- **uv rather than Poetry.** `AGENTS.md` and CI already expected uv. It has first-class workspaces with a single lockfile and dependency groups, and it installs Python itself, which removes a prerequisite. Poetry has no native workspaces, and keeping it would have kept the contradiction.
- **Many small packages rather than one.** A `pyproject.toml` per package makes the dependency direction physical. The engine declares no runtime dependencies, so importing numpy or FastAPI there is a visible change that deptry and import-linter reject. The server image installs only the server's dependency closure, so training code cannot slip into it. A single package would share one dependency set and leave the boundaries to convention. Several repositories would cost a solo developer far more than they return, and would break atomic changes to the shared contract.
- **Python 3.13.** It is the version the project documents already named, and every library in the stack supports it. A later upgrade is one pull request: `.python-version`, `requires-python` and the ruff and mypy targets.
- **npm rather than pnpm or Yarn.** npm ships with Node, so no extra global tool needs installing, and with a single frontend package the workspace features of the alternatives bring nothing.
- **ruff rather than black and flake8.** One fast tool lints and formats in black's 88-column style, and also replaces isort, pyupgrade and the usual flake8 plugins.
- **mypy in strict mode.** It is the reference type checker, it has a Pydantic plugin, and strict mode is what PY118 asks for.
- **Local hooks only.** Remote hook repositories install a second copy of each tool, at a version pinned in `.pre-commit-config.yaml`, and that version drifts from the one the editor and CI use: a file can then pass in one place and be rewritten in another. Running the locked tools from the project environment means one version per tool, updated with the other dependencies, and no network access once `make setup` has run.
- **Make rather than just, Task or nox.** Make is already installed on macOS and on the CI runners, so nothing new needs installing or approving. The targets are thin wrappers around uv and npm commands, and `make help` lists them all.
- **Sphinx rather than MkDocs or a JavaScript site.** sphinx-autoapi turns the reStructuredText docstrings (PY400) into an API reference, MyST includes the Markdown ADRs unchanged, and `-W` turns a broken reference into a failed build. A JavaScript documentation site would add a second build for no gain.

## Consequences

### Positive

- A fresh clone needs only `make setup`, and `make check` is the same gate on a laptop and in CI.
- Every tool exists in exactly one version, pinned by a lockfile, so the editor, the git hooks and CI agree.
- Package boundaries are physical and dependency declarations are verified, which ADR-002 builds on.
- Documentation cannot rot silently: a broken link or heading fails `make docs`.

### Negative

- More `pyproject.toml` files to maintain, and workspace wiring each time one package starts depending on another.
- Strict mypy and strict TypeScript slow down quick prototypes, and some third-party libraries need typing work.
- Local hooks run in the project environment, so `make setup` must have run before the first commit.
- GNU Make 3.81 rules out newer Make features, and Windows contributors need WSL or another GNU make.
- Pages copied into the docs site must follow its rules: one H1, no skipped heading levels, and links only to files in the same folder.

### Neutral

- There are two package managers, one per language, each with its own lockfile. The generated `contracts/` folder is the only bridge between them (ADR-006).
- How the documentation site is organised and published is recorded later, in ADR-015 (docs stack).

## Related Guidelines

**Guidelines (Y###, PY###, TY###) - what to follow:**

- **PY118-STRICT-MODE**: mypy runs in strict mode on every package.
- **PY406-LINE-LENGTH**: ruff formats to 88 columns, and Prettier and `.editorconfig` use the same width.
- **PY400-RST-DOCSTRINGS**: sphinx-autoapi renders the reStructuredText docstrings into the API reference.
- **TY100-STRICT-MODE**: `tsc` runs in strict mode, plus `noUncheckedIndexedAccess` and `exactOptionalPropertyTypes`.
- **Y415-TDD**: fast `make test` targets keep the test-first loop short.

**Anti-patterns (Z###, PZ###, TZ###) - what to avoid:**

- **PZ102-IGNORING-TYPE-ERRORS**: mypy rejects a `type: ignore` without an error code, so every suppression is explicit and reviewable.
- **PZ300-FILE-LEVEL-NOQA**: lint exceptions live in `pyproject.toml` (such as the relaxed rules for tests), never in file-level `noqa` comments.
- **TZ101-TS-IGNORE**: type errors are fixed, not silenced.

## References

- `Makefile`, `pyproject.toml`, `.pre-commit-config.yaml`, `.python-version`, `.node-version`, `docs/conf.py`
- `.knowledge/00-getting-started/01-setup.md` and `.knowledge/00-getting-started/03-daily-workflow.md`
- [uv workspaces](https://docs.astral.sh/uv/concepts/projects/workspaces/)
- [pre-commit](https://pre-commit.com/)
- [import-linter](https://import-linter.readthedocs.io/) and [deptry](https://deptry.com/)
