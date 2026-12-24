---
paths:
  - ".knowledge/**"
  - "docs/**"
---

# Knowledge base and docs rules

- **The knowledge base is the single source.**
  - `docs/conf.py` copies `.knowledge/artifacts/architecture/*.md`, `.knowledge/00-getting-started/*.md` and `.knowledge/01-game-domain/*.md` into the Sphinx site at build time.
  - Edit those pages in `.knowledge/`, never their copies under `docs/knowledge/`.
- **The site builds with warnings as errors (`make docs`).** In every page that gets copied:
  - exactly one H1, and heading levels never skip;
  - Markdown links only to files in the same folder; mention any other file as an inline code path;
  - Mermaid diagrams go in fenced code blocks with the `mermaid` info string.
- **Indexes.** Follow the chapter and page rules in `AGENTS.md`: numbered folders and pages, and an `index.md` with a description line under every entry. Update the index whenever you add or remove a page.
- **ADRs.**
  - Use `.claude/skills/adr/SKILL.md`: one decision per ADR, named `ADR-NNN-short-title.md`.
  - Never rewrite an accepted ADR. Supersede it with a new one.
