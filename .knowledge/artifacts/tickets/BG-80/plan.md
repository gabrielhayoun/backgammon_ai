# Implementation Plan: The free-host check, ADR-016 and the decision about deploying

**File:** `.knowledge/artifacts/tickets/BG-80/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-80/spec.md`
**Task ID:** BG-80
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done; ADR-016 is Proposed, nothing is deployed
**Last Updated:** 2026-12-26
**Completed Steps:** 9 / 9

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `conf/BG-80-deployment` from `origin/main` at 84823a2 (BG-75, BG-78 merged).
- No commit, push or pull request; no `.github/`, Dockerfile, Compose or `README.md` change;
  no repository setting; no `docker`, `rm` or `kill`; no package added.
- Research is read-only: no sign-up, login, deployment or project data sent.

**Open questions (from spec Q###)**
- None blocking. Q003 (Proposed, not Accepted) and Q005 (the `SECURITY.md` edits) are worth
  review.

**Risks (from spec R###)**
- **R001-STALE**, **R002-TOOL-SUMMARIES**, **R003-OVERCLAIM**: documented in the spec.

## 1. Implementation Strategy

- The checklist first, then the evidence, then the decision, so the list cannot bend to the
  host.
- Facts about the app come from the code and BG-75's page; facts about hosts from their own
  pages, with the address and the date.

## 2. Requirements Traceability

- **F001**: P002. **F002**: P002, P003. **F003**: P004. **F004**: P005. **F005**: P006.
  **F006**: P006. **F007**: report.
- **S006-NO-CONFIG**: P008. **S007-VALIDATED**: P008.

## 3. Implementation Steps (P###)

Validation: `make docs`, `make validate-context`, `pre-commit` on the changed files.

- [x] **P001**: the spec and this plan.
- [x] **P002**: the checklist, written before any page was read (eight lines).
- [x] **P003**: the research: Hugging Face Spaces, Render Free and its database, Neon,
  Railway, Koyeb, Fly.io, Google Cloud Run, Oracle Cloud, Northflank, AWS, with a read of the
  app's own facts (the health route, the pool's pre-ping, the kill switch's read, the
  limits, the cookie, the Origin check, the logs, the headers).
- [x] **P004**: ADR-016 (Proposed), in the ADR list and the architecture page (the Hosting
  section, the list; the planned entry gone).
- [x] **P005**: the Deployment page: the outcome, running it locally, what would change, the
  security review, the runbook; the operations index.
- [x] **P006**: PRD OQ-01 closed and PRE-13 noted; `SECURITY.md` brought up to date.
- [x] **P007**: a reread of every figure against its source (BG-75's page, the code, the
  provider pages).
- [x] **P008**: validate: `make docs`, `make validate-context`, `pre-commit`; `git status`
  shows only the intended files.
- [x] **P009**: the report, with the sentences for the README (BG-79).

## 4. Results

| Check | Result |
|---|---|
| `make docs` (warnings are errors) | passes, no warning |
| `make validate-context` | OK: 170 XML files |
| `pre-commit` on the changed files | passes (the hooks that apply to Markdown; the code hooks have no file) |
| `git status` | `SECURITY.md`, the Deployment page and the operations index, `architecture.md`, the PRD, ADR-016 and the ticket's spec and plan only |

## 5. Deviations

- **A search summary stands in for two pages.** Oracle's free-tier FAQ and Render's
  community thread were read as search summaries (the FAQ refused the fetch); Railway's full
  terms could not be read, only a summary and the acceptable-use policy. ADR-016 says so, and
  those lines are *Hold*.
- **The ticket's "accepted" ADR is Proposed**, as the task's second branch requires.
- **No acceptance criterion about a live deployment, a smoke test or a README URL** applies:
  none was approved.
