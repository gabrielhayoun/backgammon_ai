---
paths:
  - ".knowledge/**"
  - "docs/**"
---

# Knowledge base and docs rules

- **The knowledge base is the single source.**
  - `docs/conf.py` copies seven sections into the Sphinx site at build time: `.knowledge/00-getting-started/`, `.knowledge/artifacts/architecture/`, `.knowledge/01-game-domain/`, `.knowledge/02-protocol/`, `.knowledge/03-ai/`, `.knowledge/04-frontend/` and `.knowledge/05-operations/` (`MIRRORED_SECTIONS`, BG-78).
  - Edit those pages in `.knowledge/`, never their copies under `docs/knowledge/`.
- **The site builds with warnings as errors (`make docs`).** In every page that gets copied:
  - exactly one H1, and heading levels never skip;
  - Markdown links only to files in the same folder; mention any other file as an inline code path;
  - Mermaid diagrams go in fenced code blocks with the `mermaid` info string.
- **Indexes.** Follow the chapter and page rules in `AGENTS.md`: numbered folders and pages, and an `index.md` with a description line under every entry. Update the index whenever you add or remove a page.
- **ADRs.**
  - One decision per ADR, named `ADR-NNN-short-title.md`, with the header fields and sections of the existing ones (context, decision, rationale, consequences).
  - Never rewrite an accepted ADR. Supersede it with a new one.
