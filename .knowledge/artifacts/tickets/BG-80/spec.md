# Spec: The free-host check, ADR-016 and the decision about deploying

**File:** `.knowledge/artifacts/tickets/BG-80/spec.md`
**Task ID:** BG-80
**Created:** 2026-12-26
**Author:** Hayoun-Gabriel
**Status:** Review (done on `conf/BG-80-deployment`, uncommitted, on `main` at 84823a2)

---

## Overview

- **Summary.** Decide, with evidence, whether the platform goes live (FR-510, PRD OQ-01,
  RISK-08): write the checklist of "fully free" first, apply it on the day to each host
  with the providers' own public pages, and record the outcome in ADR-016, the Deployment
  page and the PRD.
- **Problem.** The plan allows a deployment only on a host that is fully free, and free
  tiers change. The plan named Hugging Face Spaces and Render, each with Neon; the
  Deployment page carried a placeholder until this ticket; and no security review of a
  public exposure existed.
- **Goals.** An accepted-or-proposed decision that rests on dated sources; a security
  review done before any exposure; a runbook only if a deployment is proposed; no account,
  no card and no deployment without the owner.

## Success Criteria

- **S001-CHECKLIST**: the checklist is written first, in ADR-016, with one line for each of
  the ticket's conditions.
- **S002-CANDIDATES**: Hugging Face Spaces, Render Free, Neon, and at least five other
  hosts are each applied to it, line by line or to the first failing line, with every
  source's address and the date read.
- **S003-ADR**: ADR-016 states the decision and its status, is in the ADR list and the
  architecture page, and out of the planned list.
- **S004-OUTCOME**: PRD OQ-01 is closed with the outcome and a pointer to ADR-016; the
  Deployment page replaces BG-78's placeholder.
- **S005-SECURITY**: the paper review is recorded and `SECURITY.md` has no stale statement.
- **S006-NO-CONFIG**: no deployment configuration is added (Z113); `.github/`, the
  Dockerfile, the Compose files and `README.md` are untouched.
- **S007-VALIDATED**: `make docs`, `make validate-context` and `pre-commit` on the changed
  files pass.

## Requirements Analysis

**Functional Requirements**

- **F001-CHECKLIST**: eight lines (Q001): L1 no card, L2 no expiring trial or credit, L3 no
  paid add-on, L4 the data lasts, L5 the container fits (BG-75's numbers), L6 sleep and
  wake are survivable (BG-36, BG-24), L7 operable without paid features, L8 the terms.
- **F002-RESEARCH**: read-only, on 2026-12-26: web search and the providers' public
  pricing, limits and terms pages. No sign-up, login, deployment or personal data sent
  (Q002).
- **F003-ADR**: `ADR-016-deployment.md`, Proposed (Q003): the checklist, the result for
  each candidate, the decision, what the owner would approve, the settings a public
  deployment needs, alternatives, consequences, sources.
- **F004-PAGE**: `.knowledge/05-operations/06-deployment.md`: the outcome, how to run the
  production stack locally, what would change, the security review and the runbook
  (deploy, smoke test, roll back, rotate a secret, a sleeping host, the credit running
  out, a full database), and the operations index (Q004).
- **F005-PRD**: OQ-01 closed; PRE-13 notes the check.
- **F006-SECURITY**: `SECURITY.md` brought up to date (Q005).
- **F007-README**: no edit (BG-79 owns it); the sentences it should say go in the report.

**Non-Functional Requirements**

- **N001-DATED**: every claim about a provider carries its source and the date; a page the
  tools could not read in full is said so.
- **N002-NO-EXPOSURE**: nothing leaves the machine except searches and page reads, none of
  which holds project or personal data.
- **N003-TOKENS**: a focused ADR and page, no essay.

**Edge Cases**

- **E001-UNSETTLED-LINE**: a line the public pages do not settle is *Hold*, not Pass: it is
  confirmed at sign-up, before anything is deployed (Q006).
- **E002-CONFLICTING-SOURCES**: Railway's own docs say the Free plan has $5 a month; a
  competitor's article says $1 after the first month. The provider's pages win, and the
  conflict is recorded as the likeliest drift.
- **E003-PAGE-INSTRUCTIONS**: two documentation pages (Fly.io, Supabase) carried text
  addressed to automated readers; it was ignored.
- **E004-PRIVATE-SOURCE**: deploying from a private repository gives a host the source; it
  is a separate approval (Q007).

**Out of Scope**

- Creating any account, deploying, a smoke test on a live URL, the sleep and wake run, and
  the Railway and Neon sign-up confirmations: all need the owner.
- Changes to `.github/`, the Dockerfile, Compose, repository settings and code (security
  headers, arena pruning, a scheduler are follow-ups).
- The README (BG-79, BG-81).

## Technical Approach

- The ADR is one decision: the host. The settings and the runbook live on the page, which is
  where an operator looks.
- BG-75's numbers decide L5: one core, 233 MiB measured with two pool workers (target 330).
  Railway's published rates turn them into an estimate of the monthly spend (ADR-016).
- The code was read for facts the review needs: the health route asks the database
  (`api/health.py`), the pool pings connections (`postgres/database.py`), the kill switch is
  read only before a paid call, the limits (`main.py`), the cookie (`api/sessions.py`),
  the Origin allowlist (`api/origins.py`), the request line (no client address) and the
  absence of security headers.

### Related ADRs

ADR-005, ADR-009, ADR-010, ADR-012, ADR-014, ADR-015, ADR-017, ADR-018, and ADR-016 (this
ticket).

### Code Quality Considerations (Coding Standards IDs)

- Z113: no configuration for a host that is not approved. Z304: the checklist covers sleep,
  a full database and an ended credit. Y100: the ADR holds the decision; the page holds the
  settings.

## Testing Strategy

- **U001**: `make docs`, with warnings as errors: ADR-016 and the page are mirrored.
- **U002**: `make validate-context`.
- **U003**: `uv run pre-commit run --files` on the changed files.
- **M001**: reread every number of the page and the ADR against its source: BG-75's page,
  the code, and the provider pages as fetched.

## Risk Assessment

- **R001-STALE**: a provider changes its tier. Mitigation: dated sources, and a re-read on
  sign-up day (ADR-016).
- **R002-TOOL-SUMMARIES**: pages were read through a summarising fetch tool, so a number may
  be mis-stated. Mitigation: key numbers were cross-read on a second page (Railway's rates
  on its pricing page and a search; Render's limits on two pages; Neon's on three).
- **R003-OVERCLAIM**: calling a pair "passing" when only the pages were read. Mitigation:
  *Hold*, Proposed, four named confirmations.

## Open Questions (decisions)

### Q001-CHECKLIST-LINES

**Decision:** the ticket's six conditions become L1 to L6, with the database's lifetime as
its own line (L4); L7 (operable without paid features) and L8 (the terms) are added because
a free plan without a shell or cron is a real limit on BG-49's operator commands, and the
ticket asks that the terms be read.

### Q002-READ-ONLY

**Decision:** no sign-up, so nothing can be confirmed that only a signed-in page shows (a
card prompt, the wake time). Those lines are *Hold* and listed as confirmations.

### Q003-PROPOSED-NOT-ACCEPTED

**Decision:** one pair passes every line, so, as the task says, ADR-016 is **Proposed**:
deploying needs the owner to approve creating the accounts, which this ticket does not have.
The ADR becomes Accepted when the owner approves, or is superseded by a local-only decision
if a confirmation fails.

### Q004-RUNBOOK-INCLUDED

**Decision:** a deployment is proposed, so the short runbook is written, marked "not run: no
account exists". No deployment file is added (Z113).

### Q005-SECURITY-MD

**Decision:** fix what is stale or missing, in the policy's own tone: the reporting channel
(GitHub's private reporting is for public repositories), the secrets (OpenAI key, metrics
token, the redactor), the metrics, the paid models and a Public deployment note with the two
open items. No code changes.

### Q006-HOLD

**Decision:** *Hold* means passes on the public pages and is confirmed at sign-up; any
confirmation that fails turns the decision local-only.

### Q007-PRIVATE-SOURCE

**Decision:** how the private source reaches Railway (its GitHub app or an upload) is named
as an approval of its own, as ADR-015 did for the documentation.
