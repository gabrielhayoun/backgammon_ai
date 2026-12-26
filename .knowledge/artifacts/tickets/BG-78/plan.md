# Implementation Plan: The documentation site, and ADR-015

**File:** `.knowledge/artifacts/tickets/BG-78/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-78/spec.md`
**Task ID:** BG-78
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done; the site is not published (the owner's decision)
**Last Updated:** 2026-12-26
**Completed Steps:** 10 / 10

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `doc/BG-78-docs-site` from `origin/main` at cd8df23 (BG-72 and BG-74 merged);
  `uv sync` done.
- No commit, push or pull request; nothing under `.github/` or `frontend/`; no repository
  setting; no `docker` command; ports 8000 and 3000 untouched (the preview used 8001 and
  stopped itself); no package added.
- BG-77 edits `frontend/README.md` at the same time; this ticket only points to it.

**Open questions (from spec Q###)**
- None blocking. Q002 (not published), Q004 (the logs and metrics pages move into the new
  operations chapter) and Q007 (the README's stale status is left to BG-79) are worth review.

**Risks (from spec R###)**
- **R001-DRIFT**, **R002-MOVED-PATHS**, **R003-CDN**: documented in the spec.

## 1. Implementation Strategy

- Documentation first: the ADR and the pages, then the configuration that mirrors them,
  then the build, then the link check.
- Each new page is checked against the rules of mirrored pages by a script (one H1, no
  skipped level, no link outside the folder, every index matching its folder); the build
  with warnings as errors is the final check.

## 2. Requirements Traceability

- **F001**: P002. **F002**: P003. **F003**: P004. **F004**: P005. **F005**: P005.
  **F006**: P006. **F007**: P007. **F008**: P002.
- **S004-BUILD**, **S005-LINKS**: P008. **S006-PUBLISH**: P002 and P007.
  **S007-VALIDATED**: P009.

## 3. Implementation Steps (P###)

Validation: `make docs`, `nice -n 10 make check`, `pre-commit` on the changed files.

- [x] **P001**: the spec and this plan.
- [x] **P002**: ADR-015 (accepted): the stack, the single source, strict builds, the link
  check by hand, the publishing decision and how to publish later, the alternatives; it
  joins the ADR list and `architecture.md`, whose integrations, hosting and CI text stop
  saying that the site is published, and which gains a Documentation subsection.
- [x] **P003**: `.knowledge/04-frontend/`: overview, board, themes, move input, the
  session layer and accessibility, with its index; one sentence points to
  `frontend/README.md` for the quality budgets.
- [x] **P004**: `.knowledge/05-operations/`: `git mv` of the logs and metrics pages from
  `00-getting-started/`; new pages for running it, settings, the operator's guide and
  deployment; the index; the two contract tests and the references to the moved paths
  (`AGENTS.md`, `Makefile` comment, the server README, `architecture.md`, ADR-018, the
  `logs.py` docstring) updated.
- [x] **P005**: `docs/conf.py`: the seven mirrored sections in the site's order, the
  chapter pages generated from each `index.md`, the link check's settings, the docstring;
  `docs/index.md` (the finished project, where to start, the captions) and `docs/api.md`.
- [x] **P006**: indexes: `.knowledge/index.md` (six chapters, and the garbled description of
  the AI chapter rewritten), the getting-started index (two entries gone), the repository
  tour (the chapters, the docs row, the M6 row).
- [x] **P007**: the README: a Documentation section and one changed sentence.
- [x] **P008**: the build and the link check: `make docs`; a clean build timed; Mermaid
  blocks counted; the site served on port 8001 and fetched; `linkcheck` run once.
- [x] **P009**: validate: `uv run pytest` on the two moved-page contract tests,
  `nice -n 10 make check`, `pre-commit` on the changed files.
- [x] **P010**: the final read of every new page against the rules, and the report.

## 4. Results

| Check | Result |
|---|---|
| `make docs` (warnings are errors) | passes, no warning |
| Clean full build (fresh output and doctrees) | 52 s wall clock, 50 s of CPU; an incremental `make docs` takes 57 s because autoapi regenerates the reference each time |
| Before this ticket | 58 s (the same step, on the same machine) |
| Mermaid | 9 blocks on the architecture page and 1 on the frontend overview are emitted as `<pre class="mermaid">`, with the pinned script (mermaid 11.12.1 from a CDN); not rendered in a browser here (Q008) |
| Preview | `python -m http.server 8001`, stopped by `timeout`: the home page, the new chapters, a reference page and search answered 200 |

**Link check** (`sphinx-build -b linkcheck`, once, 2026-12-26, outside CI): 38 external
links checked, and 6 `localhost` addresses of the examples ignored.
- 30 working;
- 6 redirected: `alembic.sqlalchemy.org`, `docs.pydantic.dev` (moved permanently to
  `pydantic.dev/docs/...`), `import-linter.readthedocs.io`,
  `testcontainers-python.readthedocs.io`, and RFC 6455 and RFC 9562 at `rfc-editor.org`
  (moved permanently to `/info/rfc.../`). They resolve; the accepted ADRs that hold them are
  not rewritten;
- 2 broken:
  - `https://github.com/gabrielhayoun/backgammon_ai` answers 404 to an anonymous request,
    because the repository is private; it opens for the owner and for anyone it is shared
    with. It is the home page's link to the source;
  - `https://jfly.uni-koeln.de/color/` (Okabe and Ito's colour-blind palette, in ADR-008)
    answered 500 after its retry: the host's fault, not a typo.

## 5. Deviations

- **Mermaid** was not rendered in a browser (Q008): only the emitted blocks and the pinned
  script were checked. Open the architecture page on port 8001 to see them.
- **The site is not published.** The ticket's "without it" branch; the acceptance
  criterion about a live deployment and a README badge pointing to it does not apply.
- **`.claude/rules/knowledge-docs.md`** still lists three mirrored folders (architecture,
  getting started, game domain). The site mirrors seven sections; the file is agent
  configuration and was left unchanged.
- **The README's status block and roadmap** still say M0 (Q007).
