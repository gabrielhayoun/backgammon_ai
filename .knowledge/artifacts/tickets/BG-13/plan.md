# Implementation Plan: React rules in the TypeScript standards pack

**File:** `.knowledge/artifacts/tickets/BG-13/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-13/spec.md`
**Task ID:** BG-13
**Created:** 2026-12-23
**Author:** Hayoun-Gabriel
**Status:** Completed; after review the commit points X001 to X005 were squashed into a
single BG-13 commit on `doc/BG-13-react-standards`

---

## Progress Summary

**Status:** Every P### step and K### checkpoint is done and green; the work was reviewed
and committed as a single BG-13 commit.
**Last Updated:** 2026-12-23
**Completed Steps:** 16 / 16

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- Branch `doc/BG-13-react-standards`, created from `main` at `fd922c9` (the M0 merge), in
  its own worktree.
- `uv sync` has run (the context tools and pre-commit); `npm ci --prefix frontend` has run
  (the lint plugins the probe loads, and `make check`).
- `xmllint` is installed (`/usr/bin/xmllint`).

**Open questions (from spec Q###)**
- All twelve were decided in the spec. **Q001-ID-RANGES-AND-GROUPS**,
  **Q006-SUSPENSE-FIRST-LOADING**, **Q009-LINT-GAPS** and **Q011-STORE-OWNERSHIP** need the
  owner's confirmation; none blocks implementation.

**Risks (from spec R###)**
- **R001-RULES-AHEAD-OF-CODE**: rules state intent and exceptions; examples use documented
  APIs (P003 to P010).
- **R002-TOOL-CLAIMS-DRIFT**: the probe checks every named lint rule (P002, P013).
- **R003-PACK-SIZE**: one file per tens; one-line descriptions (P003 to P010).
- **R004-OVER-PRESCRIPTION**: every rule has exceptions; Q006 and Q011 go to the owner.
- **R005-NON-CANONICAL-XML**: `make format-context` must change nothing (K001).

## 1. Implementation Strategy

- **Sequencing:** baseline → lint probe of the installed plugins → the five guideline files
  → the three anti-pattern files → indexes and entry points → full validation (K001) →
  catalog (K002) → example probe and formatting (K003) → `frontend.md` → repository checks
  (K004).
- **Why validation waits for P011:** the new files reference each other in both
  directions (guidelines relate to anti-patterns, anti-patterns point back in `better`),
  so references only resolve once every file exists (spec E001). Until then each file is
  checked on its own against the schema with `xmllint`.
- **Constraints:** only `.claude/context/coding-standards/typescript/**`,
  `.claude/context/coding-standards.md`, `.claude/rules/frontend.md` and
  `.knowledge/artifacts/tickets/BG-13/**` change. No file is created in the repository for
  the probe; it lives in the session scratchpad. Nothing is committed (section 7).

## 1b. Related Documentation (Optional)

- Spec: `.knowledge/artifacts/tickets/BG-13/spec.md`
- Ticket: `EPIC-01-ENGINE-BOARD.md`, section BG-13 (BG-15 and BG-16 cite the rules);
  `EPIC-02-PLAYABLE-SLICE.md`, BG-26 to BG-28
- ADRs: `ADR-002-layering-and-package-boundaries.md`, `ADR-003-legal-move-graph.md`,
  `ADR-006-contract-codegen.md`
- Blueprint: Architecture Overview (Principles 6 and 8, Technology Stack), Component 10;
  PRD FR-508
- Pack conventions: `.claude/context/AGENTS.md`, `.claude/context/README.md`,
  `.claude/skills/update-context/SKILL.md`, `.claude/context/schema/context.xsd`
- Models: `typescript/ty6xx/ty6xx-testing.xml` (guidelines), `typescript/tz3xx/` (anti-
  patterns), `python/py2xx/` (one file per tens)
- Frontend practice: `frontend/eslint.config.js`, `frontend/README.md`,
  `.claude/rules/frontend.md`

## 2. Requirements Traceability

- **F001-ID-RANGES**: P003 to P011.
- **F002-RULE-SHAPE**: P003 to P010; checked in P013.
- **F003-COMPONENTS-AND-HOOKS**: P003.
- **F004-STATE-AND-EFFECTS**: P004.
- **F005-ACCESSIBILITY**: P005.
- **F006-COMPILER-ERRORS-SUSPENSE**: P006.
- **F007-TESTING**: P007.
- **F008-ANTI-PATTERNS**: P008 to P010.
- **F009-CROSS-REFERENCES**: P003 to P010; resolved in K001.
- **F010-INDEXES-AND-ENTRYPOINTS**: P011.
- **F011-CATALOG**: P012.
- **F012-FRONTEND-RULES**: P014.
- **N001-CANONICAL-XML**: K001 (I001, I003). **N002**: P003 to P010. **N003**: P002, P013
  (I004). **N004**: P013 (I005). **N005**, **N006**: review in P015.
- **E001 to E008**: E001, E002, E003, E005 and E008 in K001; E004 and E007 in P013 and K004;
  E006 in P012.
- **Deferred:** the `no-restricted-imports` guard for `src/domain` (spec Q009) is a
  follow-up for the owner.

## 2b. Testing Strategy (High-Level)

- **No unit tests:** the ticket adds no code. The checks are the pack's own tools and a
  lint probe of the examples.
- **Probe first (P002):** before writing a rule, find out which installed lint rule, if
  any, catches each pattern, so `tool_support` only claims what is true.
- **Checkpoints:** K001 (pack valid and canonical), K002 (catalog current, new IDs
  listed), K003 (examples lint and format), K004 (repository checks).

## 3. Implementation Steps (P###)

### Work Package: Set-up

- [x] **P001-BRANCH-AND-BASELINE**: start from an up-to-date `main` and a green baseline.
  - **Purpose**: preconditions; know that every later failure is ours.
  - **What to do**: `git switch -c doc/BG-13-react-standards main`; `uv sync`;
    `npm ci --prefix frontend`; run `make validate-context`, the catalog `--check` and
    `make check`.
  - **Implements**: D001
  - **Files affected**: none
  - **Code quality**:
    - **Follows**: AGENTS.md (branch naming, public registries only)
    - **Avoids**: working on another ticket's branch
  - **Dependencies**: none
  - **Validation**: `git log --oneline -1` shows `fd922c9`; the three commands exit 0.

- [x] **P002-PROBE-LINT-BEHAVIOUR**: learn what the installed plugins catch.
  - **Purpose**: N003; spec Q009.
  - **What to do**: in the scratchpad, write `probe/eslint.config.mjs` (the frontend's
    `react-hooks` recommended, `jsx-a11y` strict, `react-refresh` vite rules and
    `no-restricted-exports`, loaded from `frontend/node_modules`), a JSON-summary script,
    and probe cases for each pattern the rules will name; lint them with
    `frontend/node_modules/.bin/eslint --config eslint.config.mjs`. Check the boundaries
    rule from stdin (`npx eslint --stdin --stdin-filename src/app/App.tsx`).
  - **Implements**: N003, C006
  - **Files affected**: none in the repository
  - **Code quality**:
    - **Follows**: TY604 (probe the real tools, not assumptions)
    - **Avoids**: claims no tool makes
  - **Dependencies**: P001
  - **Validation**: the probe's findings are recorded in the Implementation Log.

### Work Package: Guidelines (TY7xx)

- [x] **P003-TY70X-COMPONENTS-AND-HOOKS**: write TY700 to TY707.
  - **Purpose**: F003.
  - **What to do**: create the ruleset with the shape of F002; cross-reference TY201,
    TY204, TY300, TY302, TY303, Y100, Y102, Y106, Z205 and the new rules.
  - **Interface/contract notes**: root id `CTX-CODING-STANDARDS-TYPESCRIPT-TY7XX-TY70X-
    COMPONENTS-AND-HOOKS`, title "Components &amp; Hooks", version 1 (M001).
  - **Implements**: F001, F002, F003, F009, C001
  - **Files affected**:
    - **W003**: `.claude/context/coding-standards/typescript/ty7xx/ty70x-components-and-hooks.xml` (create)
  - **Code quality**:
    - **Follows**: `.claude/context/AGENTS.md` (typed elements, CDATA, explicit refs)
    - **Avoids**: bare IDs in prose; game rules in examples (ADR-003)
  - **Dependencies**: P002
  - **Validation**: `xmllint --noout --schema .claude/context/schema/context.xsd <W003>`

- [x] **P004-TY71X-STATE-AND-EFFECTS**: write TY710 to TY715.
  - **Purpose**: F004.
  - **What to do**: as P003; cross-reference TY106, TY305, TY400, TY405, TY502, Y103,
    Y221, Y225.
  - **Implements**: F001, F002, F004, F009, C001
  - **Files affected**:
    - **W004**: `.claude/context/coding-standards/typescript/ty7xx/ty71x-state-and-effects.xml` (create)
  - **Code quality**: as P003
  - **Dependencies**: P002
  - **Validation**: `xmllint --noout --schema ...` on W004

- [x] **P005-TY72X-ACCESSIBILITY**: write TY720 to TY725.
  - **Purpose**: F005.
  - **What to do**: as P003; name only the `jsx-a11y` rules the probe saw fire.
  - **Implements**: F001, F002, F005, F009, C001
  - **Files affected**:
    - **W005**: `.claude/context/coding-standards/typescript/ty7xx/ty72x-accessibility.xml` (create)
  - **Code quality**: as P003
  - **Dependencies**: P002
  - **Validation**: `xmllint --noout --schema ...` on W005

- [x] **P006-TY73X-COMPILER-ERRORS-SUSPENSE**: write TY730 to TY733.
  - **Purpose**: F006.
  - **What to do**: as P003; cross-reference TY300, TY303, TY401 to TY403, TY501, TZ300,
    TZ302, TZ305.
  - **Implements**: F001, F002, F006, F009, C001
  - **Files affected**:
    - **W006**: `.claude/context/coding-standards/typescript/ty7xx/ty73x-compiler-errors-and-suspense.xml` (create)
  - **Code quality**: as P003
  - **Dependencies**: P002
  - **Validation**: `xmllint --noout --schema ...` on W006

- [x] **P007-TY74X-TESTING**: write TY740 and TY741.
  - **Purpose**: F007.
  - **What to do**: as P003; cross-reference TY601 to TY604, Y405, Z300, Z301, Z303, Z308.
  - **Implements**: F001, F002, F007, F009, C001
  - **Files affected**:
    - **W007**: `.claude/context/coding-standards/typescript/ty7xx/ty74x-testing.xml` (create)
  - **Code quality**: as P003
  - **Dependencies**: P002
  - **Validation**: `xmllint --noout --schema ...` on W007

### Work Package: Anti-patterns (TZ4xx)

- [x] **P008-TZ40X-RENDER-PITFALLS**: write TZ400 to TZ404.
  - **Purpose**: F008.
  - **What to do**: each anti-pattern opens `better` with a `ref` to its guideline (C002);
    examples show the smell first, then the fix.
  - **Implements**: F001, F002, F008, F009, C002
  - **Files affected**:
    - **W009**: `.claude/context/coding-standards/typescript/tz4xx/tz40x-render-pitfalls.xml` (create)
  - **Code quality**:
    - **Follows**: the existing TZ style (`better` + `why_bad`)
    - **Avoids**: restating the guideline's examples word for word
  - **Dependencies**: P003 to P007
  - **Validation**: `xmllint --noout --schema ...` on W009

- [x] **P009-TZ41X-STATE-AND-EFFECT-PITFALLS**: write TZ410 to TZ415.
  - **Purpose**: F008.
  - **What to do**: as P008.
  - **Implements**: F001, F002, F008, F009, C002
  - **Files affected**:
    - **W010**: `.claude/context/coding-standards/typescript/tz4xx/tz41x-state-and-effect-pitfalls.xml` (create)
  - **Code quality**: as P008
  - **Dependencies**: P003 to P007
  - **Validation**: `xmllint --noout --schema ...` on W010

- [x] **P010-TZ42X-ARCHITECTURE-A11Y-TESTING-PITFALLS**: write TZ420 to TZ424.
  - **Purpose**: F008.
  - **What to do**: as P008.
  - **Implements**: F001, F002, F008, F009, C002
  - **Files affected**:
    - **W011**: `.claude/context/coding-standards/typescript/tz4xx/tz42x-architecture-a11y-and-testing-pitfalls.xml` (create)
  - **Code quality**: as P008
  - **Dependencies**: P003 to P007
  - **Validation**: `xmllint --noout --schema ...` on W011

### Work Package: Indexes, catalog and entry points

- [x] **P011-INDEXES-AND-ENTRYPOINTS**: register the new buckets.
  - **Purpose**: F010.
  - **What to do**: create `ty7xx/index.xml` and `tz4xx/index.xml` (tens entries whose
    labels equal the files' titles); add the `TY7xx` and `TZ4xx` hundreds entries to
    `typescript/index.xml` and bump it to version 3, updated 2026-12-23; add one line about
    the React ranges to `typescript/overview.md` and to `.claude/context/coding-standards.md`.
  - **Interface/contract notes**: M003, M004; V004.
  - **Implements**: F010, C003
  - **Files affected**:
    - **W008**: `.claude/context/coding-standards/typescript/ty7xx/index.xml` (create)
    - **W012**: `.claude/context/coding-standards/typescript/tz4xx/index.xml` (create)
    - **W013**: `.claude/context/coding-standards/typescript/index.xml` (modify)
    - **W015**: `.claude/context/coding-standards/typescript/overview.md` (modify)
    - **W016**: `.claude/context/coding-standards.md` (modify)
  - **Code quality**:
    - **Follows**: the existing index format; `.claude/skills/update-context/SKILL.md`
    - **Avoids**: renaming existing ids (N006)
  - **Dependencies**: P003 to P010
  - **Validation**: K001

- [x] **P012-REGENERATE-CATALOG**: regenerate and check the TypeScript catalog.
  - **Purpose**: F011.
  - **What to do**: `uv run python .claude/tools/context/generate_catalog.py`, then
    `--check`; count the new IDs in the catalog.
  - **Implements**: F011, C004
  - **Files affected**:
    - **W014**: `.claude/context/coding-standards/typescript/index-catalog.xml` (regenerate)
  - **Code quality**:
    - **Follows**: generated files are never edited by hand
    - **Avoids**: hand edits to the catalog
  - **Dependencies**: P011
  - **Validation**: K002

- [x] **P013-EXAMPLE-PROBE**: lint and format-check every example.
  - **Purpose**: S005 (I004, I005).
  - **What to do**: in the scratchpad, extract every `code[@lang="tsx"]` of W003 to W011
    into `<rule-id>.<kind>.<n>.tsx` (L001); lint them with the P002 config; run the
    frontend's `prettier --check` on them; fix the XML where a good example has a finding,
    a bad example lacks the finding its `tool_support` names, or Prettier would format
    differently; then re-run K001 and K002.
  - **Implements**: S005, N003, N004
  - **Files affected**: W003 to W011 (modify, if needed)
  - **Code quality**:
    - **Follows**: N003, N004
    - **Avoids**: examples that contradict their own rule
  - **Dependencies**: P012
  - **Validation**: K003

- [x] **P014-FRONTEND-RULES**: cite the new IDs in the path-scoped frontend rules.
  - **Purpose**: F012 (ticket AC 4).
  - **What to do**: replace "React components and hooks stay idiomatic" with the React
    ranges and key IDs; add TY740 and TY741 to the Tests bullet (spec Q010).
  - **Implements**: F012, C005
  - **Files affected**:
    - **W017**: `.claude/rules/frontend.md` (modify)
  - **Code quality**:
    - **Follows**: keep the file a short summary
    - **Avoids**: duplicating the rules' text
  - **Dependencies**: P012 (the IDs exist)
  - **Validation**: every ID cited in W017 appears in the catalog (`grep`).

### Work Package: Validation and close-out

- [x] **P015-FULL-VALIDATION**: run everything the repository and the brief ask for.
  - **Purpose**: S003, S006.
  - **What to do**: `make validate-context`; the catalog `--check`; `make check`;
    `uv run pre-commit run --files` on every created or changed file.
  - **Implements**: S003, S006, N005, N006
  - **Files affected**: none (fixes, if any, go to the file concerned)
  - **Code quality**:
    - **Follows**: AGENTS.md ("make check" green before handing off)
  - **Dependencies**: P013, P014
  - **Validation**: K004

- [x] **P016-CLOSE-OUT**: leave the ticket ready for review.
  - **Purpose**: traceability.
  - **What to do**: tick the steps and checkpoints, fill in the Implementation Log, set the
    plan to Completed and the spec to Review, and leave every change uncommitted.
  - **Implements**: FR-508 (process)
  - **Files affected**:
    - **W001**: `.knowledge/artifacts/tickets/BG-13/spec.md` (modify)
    - **W002**: `.knowledge/artifacts/tickets/BG-13/plan.md` (modify)
  - **Code quality**: n/a
  - **Dependencies**: P015
  - **Validation**: `git status` shows only the files of section 4.

## 4. File Change Summary (W###)

- [x] **W001**: `.knowledge/artifacts/tickets/BG-13/spec.md`
  - **Action**: Create
  - **Purpose**: the ticket spec
  - **Related specs**: all
  - **Modified in steps**: before P001, P016
- [x] **W002**: `.knowledge/artifacts/tickets/BG-13/plan.md`
  - **Action**: Create
  - **Purpose**: this plan and its log
  - **Related specs**: all
  - **Modified in steps**: every step
- [x] **W003**: `.claude/context/coding-standards/typescript/ty7xx/ty70x-components-and-hooks.xml`
  - **Action**: Create
  - **Purpose**: TY700 to TY707
  - **Related specs**: C001, F003
  - **Modified in steps**: P003, P013
- [x] **W004**: `.claude/context/coding-standards/typescript/ty7xx/ty71x-state-and-effects.xml`
  - **Action**: Create
  - **Purpose**: TY710 to TY715
  - **Related specs**: C001, F004
  - **Modified in steps**: P004, P013
- [x] **W005**: `.claude/context/coding-standards/typescript/ty7xx/ty72x-accessibility.xml`
  - **Action**: Create
  - **Purpose**: TY720 to TY725
  - **Related specs**: C001, F005
  - **Modified in steps**: P005, P013
- [x] **W006**: `.claude/context/coding-standards/typescript/ty7xx/ty73x-compiler-errors-and-suspense.xml`
  - **Action**: Create
  - **Purpose**: TY730 to TY733
  - **Related specs**: C001, F006
  - **Modified in steps**: P006, P013
- [x] **W007**: `.claude/context/coding-standards/typescript/ty7xx/ty74x-testing.xml`
  - **Action**: Create
  - **Purpose**: TY740, TY741
  - **Related specs**: C001, F007
  - **Modified in steps**: P007, P013
- [x] **W008**: `.claude/context/coding-standards/typescript/ty7xx/index.xml`
  - **Action**: Create
  - **Purpose**: the TY7xx tens index
  - **Related specs**: C003, M003
  - **Modified in steps**: P011
- [x] **W009**: `.claude/context/coding-standards/typescript/tz4xx/tz40x-render-pitfalls.xml`
  - **Action**: Create
  - **Purpose**: TZ400 to TZ404
  - **Related specs**: C002, F008
  - **Modified in steps**: P008, P013
- [x] **W010**: `.claude/context/coding-standards/typescript/tz4xx/tz41x-state-and-effect-pitfalls.xml`
  - **Action**: Create
  - **Purpose**: TZ410 to TZ415
  - **Related specs**: C002, F008
  - **Modified in steps**: P009, P013
- [x] **W011**: `.claude/context/coding-standards/typescript/tz4xx/tz42x-architecture-a11y-and-testing-pitfalls.xml`
  - **Action**: Create
  - **Purpose**: TZ420 to TZ424
  - **Related specs**: C002, F008
  - **Modified in steps**: P010, P013
- [x] **W012**: `.claude/context/coding-standards/typescript/tz4xx/index.xml`
  - **Action**: Create
  - **Purpose**: the TZ4xx tens index
  - **Related specs**: C003, M003
  - **Modified in steps**: P011
- [x] **W013**: `.claude/context/coding-standards/typescript/index.xml`
  - **Action**: Modify
  - **Purpose**: the TY7xx and TZ4xx hundreds entries
  - **Related specs**: C003, M004
  - **Modified in steps**: P011
- [x] **W014**: `.claude/context/coding-standards/typescript/index-catalog.xml`
  - **Action**: Regenerate
  - **Purpose**: the catalog with the 42 new IDs
  - **Related specs**: C004, F011
  - **Modified in steps**: P012, P013
- [x] **W015**: `.claude/context/coding-standards/typescript/overview.md`
  - **Action**: Modify
  - **Purpose**: say where the React rules are
  - **Related specs**: C003, F010
  - **Modified in steps**: P011
- [x] **W016**: `.claude/context/coding-standards.md`
  - **Action**: Modify
  - **Purpose**: name the React ranges at the root entry point
  - **Related specs**: C003, F010
  - **Modified in steps**: P011
- [x] **W017**: `.claude/rules/frontend.md`
  - **Action**: Modify
  - **Purpose**: cite the React IDs
  - **Related specs**: C005, F012
  - **Modified in steps**: P014

## 5. Integration Points (G###) (Optional)

- **G001-CATALOG-TO-WORKFLOW**: specs, plans and reviews of frontend tickets read the
  TypeScript catalog and cite TY7xx and TZ4xx IDs.
  - **Connects**: C001, C002, C004 → `/spec`, `/plan`, `/implement`, `/pr-review`
  - **Contract**: A001, A002 (the IDs), M005 (the catalog line)
  - **Implemented in**: P011, P012
- **G002-FRONTEND-RULES-TO-AGENTS**: Claude Code loads `.claude/rules/frontend.md` for any
  file under `frontend/`, so the key IDs reach every frontend change.
  - **Connects**: C005 → agents working in `frontend/`
  - **Contract**: the IDs cited in the two bullets
  - **Implemented in**: P014

## 6. Testing Checkpoints (K###)

- [x] **K001-PACK-VALID-AND-CANONICAL**: the pack is valid and already canonical.
  - **After step**: P011
  - **Run**: `make format-context` (must change nothing: `git status --short` before and
    after), `make validate-context`
  - **Validates**: I001, I003; E001 to E003, E005, E008; N001
- [x] **K002-CATALOG-CURRENT**: the catalog is current and lists the new IDs.
  - **After step**: P012
  - **Run**: `uv run python .claude/tools/context/generate_catalog.py --check`;
    `grep -c 'rule id="TY7' ...index-catalog.xml` (26) and `grep -c 'rule id="TZ4'` (16)
  - **Validates**: I002, I006; E006
- [x] **K003-EXAMPLES-LINT-AND-FORMAT**: the examples hold up.
  - **After step**: P013
  - **Run**: the probe's extraction, `eslint --config eslint.config.mjs` and
    `prettier --check` (scratchpad); then K001 and K002 again
  - **Validates**: I004, I005; S005
- [x] **K004-REPOSITORY-GREEN**: everything the repository runs.
  - **After step**: P015
  - **Run**: `make validate-context`; the catalog `--check`; `make check`;
    `uv run pre-commit run --files <W001 to W017>`
  - **Validates**: I007; S003, S006

## 7. Commit Points (X###)

Commits wait for the owner: this run leaves every change uncommitted on
`doc/BG-13-react-standards`, and the owner commits one commit per ticket after review.

- [x] **X001-SPEC-AND-PLAN**: the ticket's spec and plan (squashed into a single BG-13
  commit after review)
  - **After step**: P016
  - **Includes files**: W001, W002
  - **Message template**: `docs: add the BG-13 spec and plan (BG-13)`
- [x] **X002-REACT-GUIDELINES**: TY700 to TY741 and their index (squashed into a single
  BG-13 commit after review)
  - **After step**: P013
  - **Includes files**: W003 to W008
  - **Message template**: `docs: add React guidelines TY7xx to the TypeScript pack (BG-13)`
- [x] **X003-REACT-ANTI-PATTERNS**: TZ400 to TZ424 and their index (squashed into a single
  BG-13 commit after review)
  - **After step**: P013
  - **Includes files**: W009 to W012
  - **Message template**: `docs: add React anti-patterns TZ4xx to the TypeScript pack (BG-13)`
- [x] **X004-INDEXES-AND-CATALOG**: the pack index, catalog and entry points (squashed into
  a single BG-13 commit after review)
  - **After step**: P012
  - **Includes files**: W013 to W016
  - **Message template**: `docs: register the React rules in the TypeScript catalog (BG-13)`
- [x] **X005-FRONTEND-RULES**: the frontend rules cite the React IDs (squashed into a
  single BG-13 commit after review)
  - **After step**: P014
  - **Includes files**: W017
  - **Message template**: `docs: cite the React rules in the frontend rules (BG-13)`

Suggested message for the single commit:
`docs: add React rules to the TypeScript standards pack (BG-13)`.

## 8. Final Validation & Acceptance

- Functional validation: F001 to F012 (K001 to K003, P014)
- Non-functional validation: N001 (K001), N002 (file sizes), N003 (K003), N004 (K003),
  N005 and N006 (review in P015)
- Edge cases: E001 to E008 (K001, K002, K004)
- Manual testing steps: read the regenerated catalog's TY7xx and TZ4xx sections (I006)
- Acceptance criteria: S001 to S006

## 9. Rollback Plan

- Safe stop points: X001 to X005, once the owner commits.
- Revert procedure: nothing outside the files of section 4 changes and no code imports
  them; discarding the uncommitted changes (or reverting the single commit) restores the
  previous pack, and `generate_catalog.py` then reproduces the old catalog.

---

## Implementation Log (Populate During /implement)

## Execution Gaps vs Spec

- No requirement was dropped: F001 to F012, N001 to N006, E001 to E008 and S001 to S006
  are met; 26 guidelines (TY700 to TY741) and 16 anti-patterns (TZ400 to TZ424).
- **F002, Q003:** the spec first asked for `tool_support` only where a tool checks the
  rule; every rule now has one, which names the tools or says that the rule is a review
  check (N003 asks for exactly that). The spec was updated.
- **S005, I004:** "every named lint rule fires on the matching bad example" was too
  strict for rules whose tools cover different aspects (TY700 names three). The criterion
  now reads "fires on the bad example or on a probe case"; the spec was updated.
- **Q009:** two more lint gaps found while probing (see below) were added to the spec.

## Lessons Learned

- The canonical XML form escapes `>` in text, so `() => ...` in prose must be written
  `=&gt;` or avoided; the first canonical check of W003 failed on exactly that.
- The compiler-based `react-hooks` rules only check what they recognise as components: a
  nested component rendered inside a `map` callback escapes `static-components`.
- `react-hooks/immutability` flags assignments to props, state and hook results, but not
  mutating calls such as `push` or `sort`: `readonly` types are the real guard there.
- `jsx-a11y` (strict) ignores click handlers on SVG elements and buttons without a name,
  and `eslint-plugin-boundaries` ignores imports of npm packages.
- Prettier wrapped nine example lines over 88 columns; formatting each CDATA example with
  the frontend's own Prettier keeps the examples identical in style to the code.
- The session shell is zsh: `PIPESTATUS` is empty, so exit codes are read without pipes.

## Key Decisions and Deviations From Plan

- **Unverifiable claim dropped.** `react-hooks/preserve-manual-memoization` never fired in
  the probe (stale, missing and over-specific dependency lists; memoised values mutated
  later), so TY730, TY731 and TZ404 no longer name it.
- **TZ401's examples** render the nested component directly (which the lint catches), and
  its `tool_support` states the `map` gap.
- **TZ420's examples** were rewritten so the bad one shows only the rule in the component
  (not also a side effect in render) and the good one does not create a live region
  together with its text, which TY724 forbids.
- **One `MoveGraph` model in every example:** an immutable `graph` queried with an
  explicit `node` (`graph.destinationsFrom(node, point)`, `graph.leafAt(node)`,
  `graph.forcedPath(node)`), matching the reducer state of TY715. BG-27 designs the real
  API.
- **Links and tool notes completed:** TZ403 now relates to TY706, so every new rule is
  referenced by another; TY703, TY710 and TY712 gained a `tool_support`.
- **Example comments** name files from `src/`, the way the other path mentions do.
- **No repository file was used for the probe:** its configuration, scripts and the 84
  extracted examples live in the session scratchpad and were never committed.
- **A mistaken path, refused.** Four spec edits were first sent to the main checkout's
  path; the worktree guard refused them, nothing outside this worktree changed, and they
  were applied to the worktree copy.

## Validation Results

- **P001:** branch `doc/BG-13-react-standards` at `fd922c9`; `make validate-context` (160
  XML files), the catalog `--check` and `make check` all exit 0 before any change.
- **P002 (probe of the installed plugins, scratchpad):**
  - fire as claimed: `react-hooks/rules-of-hooks` (hook after an early return), `purity`
    (`Date.now()`, `Math.random()` keys), `globals` (module variable assigned in render),
    `refs` (ref read or written in render), `set-state-in-render`, `set-state-in-effect`,
    `static-components` (nested component rendered directly), `error-boundaries`
    (try/catch around JSX), `immutability` (assignment to a prop or a hook result),
    `exhaustive-deps`, `use-memo` (async or parameterised callback),
    `incompatible-library` (React Hook Form's `watch()`), `unsupported-syntax` (`eval`);
    `jsx-a11y/click-events-have-key-events`, `no-static-element-interactions`,
    `no-noninteractive-element-interactions`, `no-redundant-roles`, `no-autofocus`,
    `tabindex-no-positive`, `no-noninteractive-tabindex` (not for `tabIndex={-1}`),
    `interactive-supports-focus`, `alt-text`; `react-refresh/only-export-components`
    (allows constants and types); `no-restricted-exports` (default exports);
  - accepted: the lazy ref initialisation pattern; `useEffectEvent` callbacks read inside
    a subscription without being dependencies;
  - not caught: `push` and `sort` on props, nested components rendered in `map`, click
    handlers on SVG elements, buttons without a name, index keys, React imports in
    `src/domain` (checked from stdin as `src/app/App.tsx`: `boundaries` ignores npm
    packages);
  - never fired: `preserve-manual-memoization`.
- **P003 to P010:** each rules file validates against `context.xsd` with `xmllint` and is
  already canonical (scratchpad check with `context_xml.canonical_xml_string`).
- **K001:** `make format-context` leaves all 170 XML files byte-identical (checksums before
  and after); `make validate-context` reports `OK: validated 170 XML files`.
- **K002:** `generate_catalog.py --check` exits 0; the catalog lists 26 `TY7` and 16 `TZ4`
  rules and is dated 2026-12-23 (version 2, fixed by the generator).
- **K003:** 84 examples (one good and one bad per rule); the frontend's `prettier --check`
  passes on all of them; on good examples the only lint findings are
  `react-refresh/only-export-components` on the four snippets that show two files (TY704,
  TY712, TY715, TZ421); on bad examples the named rules fire.
- **P014:** the 12 IDs cited in `.claude/rules/frontend.md` are all in the catalog.
- **K004:** `make validate-context`, the catalog `--check` and `make check` (ruff,
  formatting, import contracts, deptry, ESLint, Prettier, mypy, `tsc`, pytest, Vitest,
  context validation) exit 0; `uv run pre-commit run --files` passes on W001 to W017.
- **Working tree:** `git status` lists exactly W001 to W017, all uncommitted.
