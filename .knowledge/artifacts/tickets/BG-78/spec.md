# Spec: The documentation site, and ADR-015

**File:** `.knowledge/artifacts/tickets/BG-78/spec.md`
**Task ID:** BG-78
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `doc/BG-78-docs-site`, uncommitted, on `main` at cd8df23)

---

## Overview

- **Summary.** Finish the documentation site (FR-505, US-31): a chapter for each subject
  the PRD lists, every Python package in the API reference, an introduction that describes
  the finished project, a recorded link check, and ADR-015 for the stack. Publishing is the
  owner's decision, and the owner has chosen neither to make the repository public nor to
  pay for a plan, so the site is not published.
- **Problem.** The site had five chapters and no chapter for the frontend or operations;
  the operator's pages sat inside "Getting started"; the home page spoke of milestones; the
  stack was decided in one line of ADR-001 and the planned ADR-015 did not exist; and the
  plan to publish on GitHub Pages was untested against the repository being private.
- **Goals.** A site that reads as finished and well organised; a build that stays strict
  and quick; one source for every page; the publishing decision and the way to change it
  written down.

## Success Criteria

- **S001-ADR**: ADR-015 is written and accepted, with the alternatives weighed, the
  publishing decision and how to publish later; it is in the ADR list and the architecture
  page, and out of the planned list.
- **S002-CHAPTERS**: the site has a chapter for the architecture and the ADRs, the game
  domain, the AI players, the frontend, the wire protocol and the REST reference with the
  Bot API, and operations; each chapter's `index.md` has a description line under every
  page, and `.knowledge/index.md` lists the chapters.
- **S003-CONF**: `docs/conf.py` mirrors every chapter; the API reference covers the
  engine, protocol, AI, server, training, SDK and MCP packages; `docs/index.md` describes
  the finished project.
- **S004-BUILD**: `make docs` passes with warnings as errors, Mermaid blocks are emitted,
  the build time is recorded, and every mirrored page keeps the rules of
  `.claude/rules/knowledge-docs.md`.
- **S005-LINKS**: `sphinx-build -b linkcheck` runs once and its result is recorded; it is
  not in CI.
- **S006-PUBLISH**: the site is not published; the README says how to build and read it;
  ADR-015 records the decision; `.github/` and the repository's settings are untouched.
- **S007-VALIDATED**: `make check`, `make docs` and `pre-commit` on the changed files pass.

## Requirements Analysis

**Functional Requirements**

- **F001-ADR**: `ADR-015-docs-stack.md`: the stack (Sphinx, MyST, sphinx-autoapi, Furo,
  Mermaid, copy button), the knowledge base as the single source, warnings as errors, the
  link check by hand, the publishing decision. Alternatives: MkDocs, a JavaScript site,
  `pdoc`, the knowledge base alone, moving it into `docs/`, Read the Docs, making the
  repository public or paying (Q001, Q002).
- **F002-FRONTEND**: `.knowledge/04-frontend/`: overview, board, themes, move input, the
  session layer and accessibility, distilled from `frontend/README.md` and the specs
  (Q003).
- **F003-OPERATIONS**: `.knowledge/05-operations/`: running it, settings, the operator's
  guide, reading the logs, reading the metrics (both moved from getting started) and
  deployment (Q004).
- **F004-CONF**: `MIRRORED_SECTIONS` lists the seven sections in the site's order; each
  chapter's page is generated from its `index.md`, with a description under every page
  and a hidden toctree for the navigation (Q005); `linkcheck` settings (Q006).
- **F005-HOME**: `docs/index.md` and `docs/api.md`: the finished project, where to start,
  the packages of the reference.
- **F006-INDEXES**: `.knowledge/index.md` lists six chapters and `artifacts`; the chapter
  indexes match their folders.
- **F007-README**: a Documentation section in the README with `make docs`,
  `make docs-serve` and the reason for not publishing (Q007).
- **F008-ARCHITECTURE**: `architecture.md` lists ADR-015 as accepted, and its hosting,
  CI and integrations text no longer says the site is published; a short Documentation
  subsection.

**Non-Functional Requirements**

- **N001-SINGLE-SOURCE**: no page is written in `docs/` except `index.md` and `api.md`;
  the copies under `docs/knowledge/` are generated and git-ignored.
- **N002-NO-NEW-PACKAGE**: the build needs none.
- **N003-BUILD-TIME**: about a minute for a full build, as before; recorded in the plan.
- **N004-STAYS-OUT**: no change under `.github/` or `frontend/`, and no repository setting.
- **N005-TOKENS**: new pages are short and factual and link to existing pages by name
  rather than restating them.

**Edge Cases**

- **E001-CROSS-FOLDER**: a mirrored page may not link to a page of another chapter, so
  it names it ("the Setup page of Getting started") and gives its path as inline code.
- **E002-MOVED-PAGES**: the logs and metrics pages moved, so their paths in `AGENTS.md`,
  the Makefile, the server README, the architecture page, ADR-018, a docstring and two
  contract tests change with them.
- **E003-BUDGETS**: BG-77 adds the frontend's quality budgets to the frontend README at the
  same time; this ticket describes budgets in one sentence that points there.

**Out of Scope**

- Publishing, enabling Pages, setting `PAGES_ENABLED`, and any change to `docs.yml`.
- The README hero and its stale milestone text (BG-79, BG-81); ADR-016 (BG-80).
- Editing `frontend/` or the accepted ADRs' decisions.

## Technical Approach

- The chapter folders are mirrored in the order of the site's navigation. A chapter's page
  is a definition list of `{doc}` links with the description from the chapter's `index.md`
  and a hidden toctree, so the sidebar and the page both work.
- The architecture section has no `index.md`, so its pages show their titles only.
- The link check has its own output folder and doctree cache, outside the repository, and
  ignores only `localhost` addresses, which the examples use.

### Related ADRs

ADR-001 (chose Sphinx), ADR-015 (this ticket), ADR-018 (its pages are mirrored).

### Code Quality Considerations (Coding Standards IDs)

- PY400, PY401, PY402: the docstrings the API reference renders; `docs/conf.py` has its own.
- Y304: comments in `conf.py` say why (the link check's ignore, the mirror's order).

## Testing Strategy

- **U001**: `make docs` with warnings as errors, on a clean output folder; the time is
  recorded.
- **U002**: `uv run pytest backend/server/tests/test_logs_contract.py
  backend/server/tests/test_metrics_contract.py`: the moved pages are found, and each is in
  its chapter's index.
- **I001**: `make check` and `make validate-context`.
- **I002**: `sphinx-build -b linkcheck`, once, outside CI.
- **M001**: serve the site on port 8001 and fetch the new chapters, a reference page and the
  search page. A browser render of Mermaid was not possible here (Q008).

## Risk Assessment

- **R001-DRIFT**: the frontend and operations pages restate facts that live in the
  frontend README, `AGENTS.md` and the code. Mitigation: they are short, point to the
  full source, and the settings page names the `Settings` class as the source.
- **R002-MOVED-PATHS**: a stale path to the moved pages. Mitigation: a search for the old
  path; two contract tests read the new one.
- **R003-CDN**: Mermaid loads from a CDN, so an offline reader sees a diagram's source.
  Accepted in ADR-015.

## Open Questions (decisions)

### Q001-STACK-RECORD

**Decision:** ADR-015 records the whole stack and does not supersede ADR-001, which chose
Sphinx; it adds the single-source rule, the strictness, the link check and the publishing
decision. ADR-001 stays as it is.

### Q002-PUBLISH

**Decision:** the "without it" branch of the ticket: not published. The repository is
private and the owner has chosen neither to make it public nor to pay. ADR-015 records it
and the way to publish later; `docs.yml` is not changed, since its deploy job already waits
for `PAGES_ENABLED`. No other host is used, since copying private documentation to another
provider is an external integration that needs approval. The published address is left out
of ADR-015 (an accepted ADR is not rewritten): it belongs in the README and the Deployment
page when it exists.

### Q003-FRONTEND-CHAPTER

**Decision:** create `.knowledge/04-frontend/` with six pages, distilled and not copied.
The frontend README stays the full reference and the budgets' home (E003).

### Q004-OPERATIONS-CHAPTER

**Decision:** a new chapter `05-operations/`, and the two operator pages move into it
with `git mv` and keep their numbers (04 and 05), so only the folder changes in the tests
and the references. The alternative, leaving them in Getting started and pointing to
them by path, would have left the chapter's logs and metrics pages unfindable on the site.

### Q005-GENERATED-CHAPTER-PAGES

**Decision:** generate each chapter's page from its `index.md` rather than a bare toctree,
so the site shows the descriptions that `AGENTS.md` already requires. The cost is about
forty lines in `conf.py`.

### Q006-LINKCHECK-SETTINGS

**Decision:** ignore `localhost` and `127.0.0.1` only, with a 20 second timeout and two
retries. Nothing else is ignored: the broken links are recorded, not hidden.

### Q007-README-SCOPE

**Decision:** one new section and one changed sentence. The README's status block and
roadmap are stale (they say M0), but BG-79 and BG-81 rewrite the README, so this ticket
leaves them to avoid a merge conflict.

### Q008-MERMAID-CHECK

**Decision:** verify that the build emits the Mermaid blocks and the pinned script, and
that the syntax follows the architecture page's own diagrams. A browser render needs the
Playwright browsers, which this session could not reach, so it is a manual
step: open <http://localhost:8001/knowledge/architecture/architecture.html>.
