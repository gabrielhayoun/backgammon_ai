# Implementation Plan: Publish the repository with a cleaned history

**File:** `.knowledge/artifacts/tickets/BG-94/plan.md`
**Task ID:** BG-94
**Spec:** `.knowledge/artifacts/tickets/BG-94/spec.md`
**Created:** 2026-12-29
**Status:** Done

---

## Progress Summary

All steps are done on `conf/BG-94-public-release`; the public repository is `github.com/gabrielhayoun/backgammon_ai`.

## 0. Preconditions, Open Questions, and Risks

- The owner chose a new repository with a cleaned history, under the old name, the private one renamed and kept as the archive.
- Force-pushing is not allowed, and the archive keeps its history unchanged.

## 1. Implementation Strategy

Clean the tip first, on a branch merged into the archive's `main`, so that the rewritten history ends on exactly that tree. Then rewrite a scratch clone of `main`: graft the history so that it starts at the workspace's set-up, drop the template's paths and the earlier versions of the rewritten files from every commit, map every email to the no-reply address, verify, and push to the new repository.

## 2. Requirements Traceability

| Step | Success criteria |
|---|---|
| P001 | S001, S002, S003 |
| P002 | S001 |
| P003 | S004 |
| P004 | S004, S005 |
| P005 | S005, S006 |

## 3. Implementation Steps (P###)

- **P001** On the branch: untrack the tooling and ignore it; make the context targets skip without it; rewrite the templates and the READMEs; update the pages that said private; this ticket.
- **P002** `make check` and `make docs` in a fresh worktree of the branch; merge.
- **P003** In a scratch clone of `main`: `git replace --graft` so that the history starts at the workspace's set-up, then `uvx git-filter-repo` with the template's paths inverted, the blobs of the rewritten files' earlier versions stripped, and a mailmap to the no-reply address.
- **P004** Verify the rewritten history: its last tree equals `main`'s, gitleaks and the pattern search, the template overlap of every blob, every email.
- **P005** Rename the private repository to `backgammon_ai-archive` and point the local `origin` at it; create the public `backgammon_ai` with Actions off; push `main`; turn private vulnerability reporting on; verify a fresh clone.
