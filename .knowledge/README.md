# The knowledge base

`.knowledge/` is the project's documentation: what the platform does, how it is built and why. The pages change in the same pull request as the code they describe.

- `index.md` lists the chapters: getting started, the game domain, the wire protocol, the AI players, the frontend and operations. Each chapter is a numbered folder with its own `index.md` and numbered pages, one topic per page; an `extras/` folder beside the pages holds their data, recorded games and images.
- `artifacts/` holds the design records behind the work: the product requirements, the blueprint and its tickets, the architecture overview and the decision records, and a spec and a plan for each ticket.
- The documentation site (`make docs`) mirrors the chapters and the architecture records, so those pages follow `.claude/rules/knowledge-docs.md`.

When a page is added or removed, its chapter's `index.md` changes with it, and every entry of an index has a one- or two-sentence description under its heading.
