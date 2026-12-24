# Backgammon AI: one entry point for the Python workspace and the React frontend.
# Run `make help` to list the targets. Works with GNU Make 3.81 (the macOS default).

SHELL := /bin/bash
.DEFAULT_GOAL := help

# Python workspace members that get type-checked and dependency-checked one by one.
PY_PACKAGES := backend/engine backend/ai backend/protocol backend/server
FRONTEND := frontend
NPM := npm --prefix $(FRONTEND)
DOCS_OUT := docs/_build/html

.PHONY: help setup dev test test-backend test-properties test-frontend lint lint-backend lint-frontend \
	format typecheck typecheck-backend typecheck-frontend check bench docs docs-serve \
	validate-context format-context clean

help: ## List the available targets
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z0-9_-]+:.*## / {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

setup: ## Install Python and Node dependencies and the git hooks
	uv sync
	$(NPM) ci
	uv run pre-commit install --install-hooks

dev: ## Start the frontend dev server on http://localhost:3000 (the API arrives in M2)
	$(NPM) run dev

test: test-backend test-frontend ## Run all unit tests

test-backend: ## Run the Python tests with branch coverage (fails under 90%, or the engine under 100%)
	uv run pytest --cov --cov-report=term-missing
	uv run coverage report --include='*/backgammon_engine/*' --fail-under=100

# Coverage tracing roughly doubles the cost of the property tests, and it does not need
# 2,000 examples per property to reach every branch. CI therefore checks coverage with
# the quick default profile (test-backend) and runs the strong profile here, untraced.
test-properties: ## Run the Python tests at the ci Hypothesis profile (2,000 examples per property), without coverage
	HYPOTHESIS_PROFILE=$${HYPOTHESIS_PROFILE:-ci} uv run pytest -q

test-frontend: ## Run the frontend unit tests with the coverage gates (src/domain >= 95%, src/shared >= 90%)
	$(NPM) run test:coverage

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

typecheck-backend: ## mypy --strict on each Python package (code, tests, benchmarks) and the shared test set-up
	@for pkg in $(PY_PACKAGES); do \
		echo "mypy $$pkg"; benchmarks=$$(test -d $$pkg/benchmarks && echo $$pkg/benchmarks); \
		uv run mypy $$pkg/src $$pkg/tests $$benchmarks || exit 1; \
	done
	uv run mypy backend/conftest.py

typecheck-frontend: ## TypeScript compiler, no emit
	$(NPM) run typecheck

check: lint typecheck test validate-context ## Everything CI runs; keep it green before every PR

bench: ## Time the move generators on a fixed, seeded workload (never part of check)
	uv run python backend/engine/benchmarks/movegen_benchmark.py

docs: ## Build the documentation site (warnings are errors)
	uv run --group docs sphinx-build -W --keep-going -b html docs $(DOCS_OUT)

docs-serve: docs ## Build the docs and serve them on http://localhost:8001
	uv run python -m http.server 8001 --directory $(DOCS_OUT)

validate-context: ## Validate the .claude/context coding-standards packs (needs xmllint)
	uv run python .claude/tools/context/validate_context.py

format-context: ## Rewrite the .claude/context XML files in canonical form
	uv run python .claude/tools/context/validate_context.py --fix

clean: ## Delete caches and build outputs (never source files)
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage htmlcov \
		docs/_build docs/knowledge $(FRONTEND)/dist $(FRONTEND)/coverage
