# ADR-015: The documentation stack: Sphinx over the knowledge base, published only when it costs nothing

**Status**: Accepted

**Date**: 2026-12-26

**Deciders**: Hayoun-Gabriel

**Related ADRs**: [ADR-001](ADR-001-toolchain-and-workspace.md) (chose Sphinx and its extensions in decision 6; this ADR records the whole stack, the single-source rule and the publishing decision), [ADR-002](ADR-002-layering-and-package-boundaries.md) (the packages whose docstrings the API reference renders), [ADR-018](ADR-018-observability.md) (its operator pages are mirrored into the site)

**Related Specs/Plans**: `.knowledge/artifacts/tickets/BG-78/spec.md`, `.knowledge/artifacts/tickets/BG-78/plan.md`

**Note (2026-12-29)**: the repository is public since BG-94, so GitHub Pages would now cost nothing. Turning it on is still the owner's decision, and the rest of this record stands.

## Context

The documentation site has been building since M0, and M6 finishes it: every chapter the PRD lists (FR-505), every Python package in the API reference, and an answer to where it lives. Three things need a decision on record:

- **The stack and how its parts relate.** ADR-001 named Sphinx in one line. By M6 the site mirrors seven chapters of the knowledge base, generates an API reference for seven packages and draws Mermaid diagrams, and its rules (what a page may link to, what fails the build) have grown. A reader or a new contributor needs them in one place.
- **One source.** The knowledge base in `.knowledge/` is the project's primary documentation, read on GitHub and by agents. A second copy of any page for the site would drift.
- **Publishing.** The blueprint planned GitHub Pages. GitHub Pages from a private repository needs a paid GitHub plan, and on the Free plan the repository must be public. The repository is private and the owner has chosen neither to make it public nor to pay for a plan. Turning Pages on and setting a repository variable are the owner's decisions in any case (`AGENTS.md`).

## Decision

1. **The stack.**
   - **Sphinx** builds the site, with **MyST-Parser** so that the pages stay Markdown, **sphinx-autoapi** to generate the API reference from the reStructuredText docstrings (PY400), the **Furo** theme, **sphinxcontrib-mermaid** for diagrams and **sphinx-copybutton** for code blocks.
   - They are the `docs` dependency group of the uv workspace, installed by `uv sync --group docs` and used only by `make docs`; no runtime package depends on them.
2. **The knowledge base is the single source.**
   - `docs/conf.py` copies, at every build, the architecture overview and the ADRs (`.knowledge/artifacts/architecture/`) and the chapters getting started, game domain, wire protocol, AI players, frontend and operations (`.knowledge/00-…` to `05-…`) into `docs/knowledge/`, which git ignores. The copies are never edited.
   - The chapter's page of the site is generated: the chapter's `index.md` gives each page its description, and a hidden table of contents puts the pages in the navigation. A new chapter is one more line in `conf.py`.
   - `docs/index.md` and `docs/api.md` are the only pages written in `docs/`.
3. **The API reference is generated, never written.** sphinx-autoapi reads the source of the engine, protocol, AI, server, training, SDK and MCP packages, so a public module, class or function without a docstring is a gap that the docstring rule (PY401) already closes.
4. **Warnings are errors.** `make docs` runs `sphinx-build -W --keep-going`, so a broken reference, a skipped heading level or a malformed directive fails the build, and `docs.yml` runs the same target on every change. The pages that the site mirrors keep three rules: one H1 and no skipped heading levels, Markdown links only to files in the same folder (any other file is an inline code path), and Mermaid diagrams in fenced `mermaid` blocks, which GitHub and the site both render.
5. **Mermaid renders in the reader's browser.** The extension loads Mermaid's script from a CDN, pinned to a version, so no diagram is an image to maintain. Offline, a diagram shows its source.
6. **External links are checked by hand, once.** `sphinx-build -b linkcheck` reads every external link, and its result is recorded in the ticket's folder. It is never part of CI: external sites flake, and a flaky required check teaches people to ignore it.
7. **The site is not published.** The owner chose neither to make the repository public nor to pay for a plan, so no address exists.
   - `docs.yml` still builds the site on every change, which is what keeps it from rotting, and its deploy job stays off: it runs only when the repository variable `PAGES_ENABLED` is `true`, and nobody has set it. The workflow is unchanged.
   - The README says how to build and read the site: `make docs`, then `make docs-serve` and <http://localhost:8001>.
   - **To publish later:** make the repository public or move to a paid plan; enable Pages with GitHub Actions as its source (Settings, then Pages); set `PAGES_ENABLED` to `true`; push to `main`. The deploy job then publishes `docs/_build/html`. The address belongs in the README and the Deployment page, since an accepted ADR is not rewritten.
   - No other host is used. Copying a private repository's documentation to another provider's account is an external integration that exposes the content and needs the owner's approval, and none was given.

## Rationale

- **Sphinx renders what the project already writes.** The docstrings are reStructuredText (PY400), which sphinx-autoapi turns into cross-linked pages with no second docstring style; MyST lets the ADRs and chapters stay Markdown, readable on GitHub unchanged.
- **Mirroring keeps one source.** Sphinx reads only its own source directory. Copying at build time, rather than moving the knowledge base into `docs/`, keeps `.knowledge/` where the repository's agents and its rules expect it, and keeps the copies disposable.
- **A strict build is the test.** A page that links outside its folder, skips a heading or names a missing target fails before it merges, which is the only way a site of this size stays correct without someone reading it all.
- **A generated chapter page costs nothing to keep.** The description of a page lives once, in the chapter's index, which `AGENTS.md` already requires; the site reuses it.
- **Not publishing costs nothing and loses little.** The site builds in about a minute on any machine that has uv, the README says how, and the repository's reader sees the same pages on GitHub. A public address is worth paying for only when the repository is meant to be public.

Alternatives considered:

- **MkDocs with Material and mkdocstrings:** pleasant to write, and the closest rival. Rejected because the project's docstrings are reStructuredText (PY400), which Sphinx renders natively and mkdocstrings reads less completely, and because including Markdown from a folder outside `docs/` needs an extra plugin.
- **A JavaScript site (Docusaurus, Nextra, VitePress):** a second toolchain for a Python project, and no native API reference for Python. Rejected in ADR-001.
- **`pdoc` or plain `autodoc`:** an API reference only, with no narrative pages and no strict check of them.
- **The knowledge base alone, on GitHub:** zero build, but no API reference, no search, no check that links and headings hold, and a portfolio reader must browse a repository to read the design.
- **Moving the knowledge base into `docs/`:** one tree, no mirroring, but it breaks the layout that `AGENTS.md`, the skills and the rules rely on.
- **Read the Docs or another free host:** free hosting is for public projects, and it adds an account and a webhook to a private repository. Rejected for the same reason as publishing from GitHub.
- **Making the repository public, or a paid plan, now:** both are the owner's choices, with consequences (public code, a recurring cost) that this ticket does not own.

## Consequences

### Positive

- One source: a page is edited once and read in the repository and on the site.
- The site cannot drift from the code: the API reference is generated, and a broken page fails the build.
- A chapter is added with one line of configuration and an index.
- Nothing is published without the owner's decision, and the way to publish is written down.

### Negative

- Mirrored pages obey stricter rules than ordinary Markdown (same-folder links only), so a page names other files as code paths, which are not clickable on the site.
- The site is not on the web: a reader who wants it builds it, and the portfolio's reader finds the pages in the repository first.
- A diagram needs the reader to be online on the site; the source stays readable.
- The API reference build is the slowest part, about a minute for the whole site, and grows with the code.
- The copies in `docs/knowledge/` can mislead someone who edits them; the rules file and this ADR say not to.

### Neutral

- ADR-015 is written after ADR-017 and ADR-018 because the numbers were reserved by the blueprint; it records a decision that has held since ADR-001.
- If the owner later publishes the site, this ADR stands: that step only turns on the deploy job that already exists.

## Related Guidelines (Optional)

**Guidelines (Y###) - what to follow:**
- **Y304-COMMENT-WHY-NOT-WHAT**: the ADR and the comments of `docs/conf.py` say why the site is built as it is.
- **PY400-RST-DOCSTRINGS**, **PY401-DOCSTRING-COVERAGE**, **PY402-MODULE-DOCSTRINGS**: reStructuredText docstrings on every public module, class and function, which the API reference renders.

## References

- `docs/conf.py`: the stack's configuration, the mirrored chapters and the link check's settings.
- `Makefile`: `make docs` and `make docs-serve`.
- `.github/workflows/docs.yml`: the build on every change and the deploy job behind `PAGES_ENABLED`.
- `.claude/rules/knowledge-docs.md`: the rules of the mirrored pages.
- `.knowledge/05-operations/06-deployment.md`: the deployment page, with how to build, read and publish the site.
