# Architecture records

- `architecture.md` is the system overview: the goals, the components, the turn flow, the runtime view, the quality requirements and the list of decision records.
- `ADR-<NNN>-<short-title>.md` records one decision, for example `ADR-003-legal-move-graph.md`, numbered in sequence. A new ADR joins the list at the end of `architecture.md`.
- An accepted ADR is not rewritten: a later ADR supersedes it, and the earlier one's status says so. A dated note may record a change of circumstances that leaves the decision standing.
- Every file here but this README is copied into the docs site, so `.claude/rules/knowledge-docs.md` applies: one H1, no skipped heading levels, and links only to files in this folder.
