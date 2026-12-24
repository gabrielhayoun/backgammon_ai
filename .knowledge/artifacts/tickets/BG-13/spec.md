# Spec: React rules in the TypeScript standards pack

**File:** `.knowledge/artifacts/tickets/BG-13/spec.md`
**Task ID:** BG-13
**Created:** 2026-12-23
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `doc/BG-13-react-standards`, uncommitted; Q001, Q006,
Q009 and Q011 need the owner's confirmation)

---

## Overview

- **Summary.** Add React guidelines (TY7xx) and anti-patterns (TZ4xx) to the TypeScript
  standards pack under `.claude/context/coding-standards/typescript/`, regenerate its
  catalog, and make `.claude/rules/frontend.md` cite them.
- **Problem.** The pack covers TypeScript (TY1xx to TY6xx, TZ1xx to TZ3xx) but has no React
  rules, and `.claude/rules/frontend.md` only says that "React components and hooks stay
  idiomatic", which nobody can cite. BG-15 and BG-16, the first React tickets, are blocked
  on this one, and BG-26 to BG-28 will cite the same IDs.
- **Goals.**
  - A citable React rule set that encodes decisions the project has already taken
    (ADR-002, ADR-003, ADR-006, blueprint Component 10 and Architectural Principles 6
    and 8, the approved build plan's Frontend section, `frontend/eslint.config.js`).
  - Every rule is actionable: a one-line description for the catalog, why it matters,
    when it applies, its exceptions, and good and bad TSX examples.
  - Claims about tooling are true for the installed versions, checked with a lint probe.

## Success Criteria

- **S001-REACT-RULES-IN-PACK**: React guidelines and anti-patterns exist under
  `.claude/context/coding-standards/typescript/`, in the pack's XML structure, in the new
  TY7xx and TZ4xx ranges (ticket AC 1, Q001).
- **S002-TOPICS-COVERED**: the rules cover every topic of ticket AC 2 and of the brief
  (F003 to F008); the traceability table in C001 and C002 maps each topic to its IDs.
- **S003-CATALOG-AND-INDEXES**: the indexes are updated, the catalog is regenerated with
  `generate_catalog.py`, and `make validate-context` and
  `uv run python .claude/tools/context/generate_catalog.py --check` pass (ticket AC 3).
- **S004-FRONTEND-RULES-CITE-IDS**: `.claude/rules/frontend.md` refers to the new IDs
  (ticket AC 4).
- **S005-EXAMPLES-VERIFIED**: the good TSX examples have no findings from the frontend's
  `react-hooks`, `jsx-a11y` and `react-refresh` rules (apart from snippets that show two
  files, which the probe sees as one), every lint rule named in a `tool_support` has been
  seen firing in the probe (on the rule's bad example or on a probe case), and every
  example is formatted as Prettier formats the frontend (88 columns).
- **S006-GREEN-REPOSITORY**: `make check` passes, and
  `uv run pre-commit run --files <every created or changed file>` passes.

## Requirements Analysis

**Functional Requirements**

- **F001-ID-RANGES**: guidelines take TY700 to TY799 and anti-patterns TZ400 to TZ499,
  grouped in tens by topic (Q001):

  | Tens | Topic | IDs |
  |---|---|---|
  | TY70x | Components and hooks | TY700 to TY707 |
  | TY71x | State and effects | TY710 to TY715 |
  | TY72x | Accessibility | TY720 to TY725 |
  | TY73x | Compiler, error boundaries and Suspense | TY730 to TY733 |
  | TY74x | Testing | TY740, TY741 |
  | TZ40x | Render pitfalls | TZ400 to TZ404 |
  | TZ41x | State and effect pitfalls | TZ410 to TZ415 |
  | TZ42x | Architecture, accessibility and testing pitfalls | TZ420 to TZ424 |

- **F002-RULE-SHAPE**: every rule has, in the schema's order (Q003):
  - `desc`: one or two sentences, the line the catalog shows;
  - for an anti-pattern, `better`, opening with a `ref` to the guideline that replaces it;
  - the reason: `rationale` for a guideline, `why_bad` for an anti-pattern;
  - `when_to_use`: where the guideline applies, or when a reviewer should flag the
    anti-pattern;
  - `exceptions`;
  - `examples` with at least one good and one bad TSX example (`lang="tsx"`) in CDATA;
  - `related` refs to existing TY/TZ/Y/Z rules and to the other new rules;
  - `tool_support`: the tools that check the rule, or "a review check" when none does
    (N003).
- **F003-COMPONENTS-AND-HOOKS**: function components and the rules of hooks; pure
  rendering; rules and services kept out of components (`WsClient`, `GameSession`,
  `BoardGeometry` and `MoveGraph` are classes in `domain` or `shared`); custom hooks as the
  adapters between React and those classes; the layer rules (app → features → shared →
  domain, no React in `domain`); readonly props; keys and lists (TY700 to TY707).
- **F004-STATE-AND-EFFECTS**: where state lives (component state, Zustand vanilla stores,
  TanStack Query for server state, the router for navigable state); server state through
  Query; vanilla stores with selectors; derived values computed, not stored; effects only
  for synchronisation, with cleanup; reducers for multi-step UI state (TY710 to TY715).
- **F005-ACCESSIBILITY**: semantic HTML first; React Aria Components for widgets; roles,
  accessible names and states; keyboard and focus management; announcements of changes
  away from the focus; reduced motion (TY720 to TY725).
- **F006-COMPILER-ERRORS-SUSPENSE**: code the React Compiler can optimise; no manual
  memoisation unless measured; error boundaries; Suspense for loading (TY730 to TY733).
- **F007-TESTING**: Testing Library queries by role and name with `userEvent`; MSW and
  fakes at the network edge only (TY740, TY741).
- **F008-ANTI-PATTERNS**: one anti-pattern for each common way to break the guidelines
  (TZ400 to TZ424), each pointing to its guideline in `better`.
- **F009-CROSS-REFERENCES**: rules link to the existing rules they build on (for example
  TY204, TY300, TY303, TY405, TY604, Y103, Y225, Z300, Z303) and to each other, only with
  `<ref id="..."/>` elements, never with bare IDs in prose.
- **F010-INDEXES-AND-ENTRYPOINTS**: `typescript/index.xml` lists TY7xx and TZ4xx;
  `ty7xx/index.xml` and `tz4xx/index.xml` list their tens; the TypeScript `overview.md` and
  `.claude/context/coding-standards.md` say where the React rules are.
- **F011-CATALOG**: `typescript/index-catalog.xml` is regenerated and lists the 42 new IDs
  with their one-line descriptions.
- **F012-FRONTEND-RULES**: `.claude/rules/frontend.md` replaces "React components and hooks
  stay idiomatic" with the React ranges and the key IDs, and cites TY740 and TY741 in its
  Tests bullet (Q010).

**Non-Functional Requirements**

- **N001-CANONICAL-XML**: every new or changed XML file is valid against
  `.claude/context/schema/context.xsd` and already in the canonical form that
  `make format-context` writes: attribute order, rules sorted by ID, refs sorted by ID,
  two-space indentation, code in CDATA, LF endings, no trailing whitespace.
- **N002-SELECTIVE-LOADING**: one ruleset file per tens group, so an agent working on, say,
  accessibility loads one file of 100 to 375 lines; descriptions read well as catalog
  lines.
- **N003-TRUE-TOOL-CLAIMS**: `tool_support` names only tools and rules that are configured
  in the repository (`frontend/eslint.config.js`, `tsconfig.app.json`, `vite.config.ts`) or
  are part of the planned stack, and says plainly when a rule is a review check; every
  named lint rule is shown to fire by the probe (S005).
- **N004-PROJECT-VOCABULARY**: examples use the project's own concepts (board, move graph,
  `GameSession`, `WsClient`, overlay buttons, theme presets), its formatting (Prettier, 88
  columns, double quotes), named exports and relative imports, and no game rules.
- **N005-LANGUAGE**: prose in British English, like the ticket and the blueprint
  ("synchronisation", "memoisation", "colour"); IDs avoid words that are spelt differently
  in British and American English, so searches find them either way.
- **N006-STABLE-IDS**: no existing rule ID, file id or path changes; the new IDs are
  permanent once published (`.claude/context/AGENTS.md`).

**Dependencies**

- **D001-BG-1-FOUNDATIONS**: the standards pack, its tools (`validate_context.py`,
  `generate_catalog.py`, `context_xml.py`), `xmllint` and the frontend lint set-up from
  M0, merged on `main` (`fd922c9`).
- **D002-FRONTEND-LINT-PLUGINS**: `eslint-plugin-react-hooks` 7.1.1 (React Compiler rules
  in its `recommended` set), `eslint-plugin-jsx-a11y` 6.10.2 (`strict`),
  `eslint-plugin-react-refresh` 0.5.8, `eslint-plugin-boundaries` 7.4.5, and the
  `no-restricted-exports` rule, as configured in `frontend/eslint.config.js`.
- **D003-REACT-19**: React 19.3.1, which exports `useEffectEvent`, `Activity` and the
  root error callbacks used by the rules; the React Compiler runs through
  `@rolldown/plugin-babel` (`vite.config.ts`).
- **D004-STACK-NOT-YET-INSTALLED**: TanStack Router and Query, Zustand, React Aria
  Components, Motion, React Hook Form and MSW belong to the approved stack (blueprint,
  Technology Stack) but are installed by later tickets (BG-15, BG-16, BG-26 to BG-28);
  the rules describe their intended use (Q005).
- **D005-CONSUMERS**: BG-15 and BG-16 cite these IDs first; BG-26, BG-27 and BG-28 are
  related.

**Edge Cases**

- **E001-REF-INTEGRITY**: a `ref` to an ID that does not exist fails
  `make validate-context`; forward references between new files are only valid once
  every file exists, so full validation runs after the last rules file (plan K001).
- **E002-LABEL-EQUALS-TITLE**: a tens entry's `label` must equal its rules file's `title`,
  or the validator fails.
- **E003-UNIQUE-TITLES**: two rules files in one folder may not share a title
  (case-insensitive).
- **E004-CDATA-TERMINATOR**: no example may contain `]]>`; the canonicaliser refuses it.
- **E005-ESCAPING**: `&`, `<` and `>` in attributes and text are written as entities
  (`&amp;` in labels such as "Components &amp; Hooks"); code in CDATA stays raw.
- **E006-CATALOG-DATE**: the catalog's `updated` is the latest `updated` of the hundreds
  indexes, so it becomes 2026-12-23; its `version` is fixed at 2 by the generator.
- **E007-TRAILING-WHITESPACE**: the pre-commit `trailing-whitespace` hook would rewrite
  XML lines; no line, CDATA included, may end in spaces.
- **E008-GLOBAL-UNIQUENESS**: rule IDs are unique across every pack; TY7xx and TZ4xx are
  unused in the general, Python, Java and TypeScript packs.

**Out of Scope**

- Changing `frontend/eslint.config.js`, for example to forbid React in `src/domain` with
  `no-restricted-imports` (follow-up proposed in Q009).
- Installing the stack's libraries; writing React code; ADR-007 and ADR-008 (BG-15,
  BG-16).
- Pre-existing quirks of the pack: the `source` attributes that point to Markdown files
  which no longer exist, the context `README.md` usage convention that lists only the
  general and Python IDs, the spec skill that names only the Python and Java packs.
- Publishing the standards on the docs site (`generate_context_reference.py` is not wired
  into the build).

## Technical Approach

- **Two new hundreds buckets.** `ty7xx/` and `tz4xx/`, each with an `index.xml` of tens
  entries and one ruleset file per tens (Q002), registered in `typescript/index.xml`.
- **Authoring.** Rules are written by hand in canonical form, then `make format-context`
  is run to prove the form is canonical (it must change nothing) and
  `make validate-context` checks schema, IDs, labels and refs.
- **Catalog.** `uv run python .claude/tools/context/generate_catalog.py` regenerates
  `typescript/index-catalog.xml`; `--check` proves it is current.
- **Content sources.** ADR-002 (layers inside the frontend), ADR-003 (no rules in
  TypeScript; the move graph), ADR-006 (generated client, Zod at the boundary, shared
  fixtures), blueprint Component 10 (structure, board, interaction, feel, themes) and
  Technology Stack, the build plan's Frontend section, `frontend/eslint.config.js`,
  `frontend/README.md` and `.claude/rules/frontend.md`.
- **Example lint probe.** A throwaway script in the session scratchpad extracts every TSX
  example from the new XML files and lints it with a scratch ESLint config that loads the
  frontend's installed `react-hooks`, `jsx-a11y` and `react-refresh` plugins and the
  `no-restricted-exports` rule (no type information, since the examples are fragments);
  the same extraction is checked with the frontend's Prettier. Nothing of the probe is
  committed and no file is created in the repository for it (C006).

### Related ADRs

- `ADR-002-layering-and-package-boundaries.md`: the layers inside the frontend and a
  React-free `src/domain` (TY703, TY705).
- `ADR-003-legal-move-graph.md`: no rules code in TypeScript; the client walks the server's
  graph (TY703, TZ420).
- `ADR-006-contract-codegen.md`: the generated SDK, Zod validators and TanStack Query
  options; shared fixtures for tests (TY711, TY741).
- No new ADR: the rules encode decisions these ADRs and the blueprint already took; the ID
  range is a convention of the pack (Q001). ADR-007 and ADR-008 come with BG-15 and BG-16.

### Code Quality Considerations (Coding Standards IDs)

- **The deliverable is standards**, so the rules themselves carry the IDs. The XML follows
  `.claude/context/AGENTS.md` (typed elements, explicit refs, deterministic order).
- **Existing IDs the new rules build on** (their `ref`s): TY101, TY106, TY107, TY201,
  TY202, TY204, TY300, TY302, TY303, TY305, TY400, TY401 to TY403, TY405, TY501, TY502,
  TY601 to TY604; TZ101, TZ107, TZ200, TZ204, TZ300, TZ302, TZ303, TZ305; Y100, Y102,
  Y103, Y106, Y113, Y221, Y225, Y405, Y414; Z102, Z205, Z300, Z301, Z303, Z306, Z308.
- **Anti-patterns avoided while authoring:** duplicated rules (each anti-pattern points to
  one guideline instead of restating it), speculative tooling claims (N003), and bare IDs
  in prose (F009).

## Detailed Component Design

- **C001-TY7XX-REACT-GUIDELINES** (`typescript/ty7xx/`): the guidelines.
  - **A001-GUIDELINE-IDS**, by file:

    | ID | Rule |
    |---|---|
    | **`ty70x-components-and-hooks.xml`** | **Components & Hooks** |
    | TY700-FUNCTION-COMPONENTS | Named function components at module top level; one class only, the error boundary |
    | TY701-RULES-OF-HOOKS | Hooks at the top level, unconditionally, named `use…` |
    | TY702-PURE-RENDER | Rendering is pure: no mutation, side effects, ref access or `setState` |
    | TY703-LOGIC-OUTSIDE-COMPONENTS | Rules and services live in `domain`/`shared` classes; no game rules at all |
    | TY704-HOOKS-AS-ADAPTERS | Custom hooks subscribe to services and stores; never read mutable fields in render |
    | TY705-LAYERED-REACT-CODE | React code in `app`, `features` (through `index.ts`) or `shared`; none in `domain` |
    | TY706-READONLY-PROPS | Readonly props interfaces, `on…` callbacks, composition over flags |
    | TY707-STABLE-KEYS | Keys from domain identity; a changed key resets a subtree |
    | **`ty71x-state-and-effects.xml`** | **State & Effects** |
    | TY710-STATE-PLACEMENT | One owner per fact: Query, a vanilla store, the router or local state |
    | TY711-QUERY-FOR-SERVER-STATE | REST data through the generated TanStack Query options and mutations |
    | TY712-VANILLA-STORES | Service-owned Zustand vanilla stores, read with narrow selectors |
    | TY713-DERIVE-DONT-STORE | Compute derived values during render; reset with a key |
    | TY714-EFFECTS-ONLY-FOR-SYNC | Effects synchronise with external systems, with full dependencies and cleanup |
    | TY715-REDUCERS-FOR-UI-STATE | Multi-step UI state as a union and a pure reducer |
    | **`ty72x-accessibility.xml`** | **Accessibility** |
    | TY720-SEMANTIC-HTML-FIRST | Native elements first; the SVG is decorative, the overlay takes input |
    | TY721-REACT-ARIA-WIDGETS | Widgets from React Aria Components, wrapped once in `shared/ui` |
    | TY722-NAMES-ROLES-AND-STATES | Every control has a role, a name and its state; never colour alone |
    | TY723-KEYBOARD-AND-FOCUS | Keyboard operable; roving focus; focus moved and restored on purpose |
    | TY724-ANNOUNCE-CHANGES | One live region announces changes away from the focus |
    | TY725-REDUCED-MOTION | Honour `prefers-reduced-motion`; motion never carries meaning alone |
    | **`ty73x-compiler-errors-and-suspense.xml`** | **Compiler, Errors & Suspense** |
    | TY730-COMPILER-FRIENDLY-CODE | Follow the Rules of React; immutable values; zero `react-hooks` findings |
    | TY731-MEMO-ONLY-WHEN-MEASURED | No `useMemo`, `useCallback` or `memo` without a measurement or identity need |
    | TY732-ERROR-BOUNDARIES | Route and region boundaries with recovery; handler errors handled at source |
    | TY733-SUSPENSE-FOR-LOADING | Suspense boundaries, `useSuspenseQuery`, loaders that prefetch |
    | **`ty74x-testing.xml`** | **React Testing** |
    | TY740-TEST-LIKE-A-USER | Query by role and name, act with `userEvent`, assert what users see |
    | TY741-MOCK-THE-NETWORK-EDGE | MSW and socket fakes at the edge; real providers above it |

  - **Follows:** TY204, TY300, TY302 (the rules restate them for React where needed).
    **Avoids:** Z113 (only rules the project's own decisions or tools justify).

- **C002-TZ4XX-REACT-ANTI-PATTERNS** (`typescript/tz4xx/`): the anti-patterns.
  - **A002-ANTI-PATTERN-IDS**, by file:

    | ID | Anti-pattern | Better |
    |---|---|---|
    | **`tz40x-render-pitfalls.xml`** | **Render Pitfalls** | |
    | TZ400-SIDE-EFFECTS-IN-RENDER | Commands, store writes, clocks or `setState` during render | TY702 |
    | TZ401-NESTED-COMPONENT-DEFINITIONS | Components defined or created inside components | TY700 |
    | TZ402-INDEX-OR-RANDOM-KEYS | Index or random keys on changing lists | TY707 |
    | TZ403-MUTATING-RENDERED-VALUES | In-place changes to props, state, snapshots or query data | TY303 |
    | TZ404-REFLEXIVE-MEMO | `useMemo`, `useCallback` or `memo` by habit | TY731 |
    | **`tz41x-state-and-effect-pitfalls.xml`** | **State & Effect Pitfalls** | |
    | TZ410-STATE-SYNCED-BY-EFFECTS | Derived or mirrored state kept in step by effects | TY713 |
    | TZ411-EFFECTS-AS-EVENT-HANDLERS | User actions carried out by effects that watch flags | TY714 |
    | TZ412-EFFECTS-WITHOUT-CLEANUP | Subscriptions, listeners or timers never undone | TY714 |
    | TZ413-SUPPRESSED-HOOK-RULES | `react-hooks` findings silenced or dependencies left out | TY714 |
    | TZ414-FETCHING-IN-EFFECTS | `useEffect` + `fetch` + `useState` for server data | TY711 |
    | TZ415-SERVER-DATA-IN-CLIENT-STATE | Query results copied into state, context or stores | TY710 |
    | **`tz42x-architecture-a11y-and-testing-pitfalls.xml`** | **Architecture, Accessibility & Testing Pitfalls** | |
    | TZ420-RULES-IN-COMPONENTS | Game rules or domain logic inside components | TY703 |
    | TZ421-SERVICES-CREATED-IN-RENDER | `new WsClient()`, `new QueryClient()` or `createStore()` in render | Y103 |
    | TZ422-CLICKABLE-NON-INTERACTIVE-ELEMENTS | Clicks on `div`, `span` or SVG shapes | TY720 |
    | TZ423-TESTING-IMPLEMENTATION-DETAILS | Test ids, selectors, `fireEvent`, internal state | TY740 |
    | TZ424-MOCKING-INSIDE-THE-APP | `vi.mock` of the app's own hooks, stores or client | TY741 |

  - **Follows:** the existing anti-pattern style (`better` opens with a `ref`).
    **Avoids:** restating the guideline: the anti-pattern's examples show the smell and
    its fix, which the guideline's examples do not repeat word for word.

- **Topic traceability (S002).**

  | Required topic (ticket AC 2 or the brief) | IDs |
  |---|---|
  | Function components and the rules of hooks | TY700, TY701, TZ401 |
  | No side effects in render; effects only for synchronisation; cleanup | TY702, TY714, TZ400, TZ411, TZ412, TZ413 |
  | Rules and services out of components; classes in `domain`/`shared` | TY703, TY704, TZ420, TZ421 |
  | Custom hooks for logic | TY704 |
  | Code the React Compiler can optimise; no manual memo unless measured | TY730, TY731, TZ403, TZ404 |
  | Accessible interactive elements (React Aria Components, roles, names) | TY720 to TY723, TZ422 |
  | Focus management, announcements, reduced motion | TY723, TY724, TY725 |
  | Where state lives (component state, Zustand vanilla stores, TanStack Query) | TY710, TY711, TY712, TZ414, TZ415 |
  | No derived state in effects | TY713, TZ410 |
  | Keys and lists | TY707, TZ402 |
  | Error boundaries and Suspense | TY732, TY733 |
  | Testing: Testing Library by role, MSW at the edge | TY740, TY741, TZ423, TZ424 |
  | The project's boundary rules | TY705 |

- **C003-PACK-INDEXES-AND-ENTRYPOINTS**: `typescript/index.xml` (version 3) gains
  `TY7xx` ("React") and `TZ4xx` ("React Pitfalls"); `ty7xx/index.xml` and
  `tz4xx/index.xml` (version 1) list the tens; `typescript/overview.md` and
  `.claude/context/coding-standards.md` name the React ranges in one line each.
  - **Follows:** the existing index format (attribute order, `doc_ref` children).

- **C004-CATALOG**: `typescript/index-catalog.xml`, generated, never edited by hand.

- **C005-FRONTEND-RULES**: `.claude/rules/frontend.md`, two bullets edited (Q010).

- **C006-EXAMPLE-LINT-PROBE** (scratchpad only, not committed): an extraction script,
  a scratch `eslint.config.mjs` that imports the plugins from `frontend/node_modules`, a
  summary script, and a formatting script that runs the frontend's Prettier on each
  example and writes the result back into its CDATA. Run with the frontend's `eslint`
  binary and `prettier --check`.
  - **L001-EXAMPLE-EXTRACTION**: parse each new rules file with ElementTree; write every
    `code[@lang="tsx"]` text to `<rule-id>.<good|bad>.<n>.tsx`; lint; list findings per
    file; compare with the rule's `tool_support`.

## Data Model

- **M001-RULESET-FILE**: root `<rules id="CTX-CODING-STANDARDS-TYPESCRIPT-<FOLDER>-<FILE>"
  title="..." kind="ruleset" version="1" updated="2026-12-23" status="active">`, with no
  `source` attribute (Q003), children `<rule>` sorted by ID.
- **M002-RULE**: `<rule id="...">` with the children of F002, in the order of the schema's
  `rule_t`: `desc`, `better`, `why_bad`, `when_to_use`, `exceptions`, `rationale`,
  `examples`, `related`, `tool_support`.
  - **V001-RULE-ID-FORMAT**: `^[A-Z]{1,2}\d{3}-[A-Z0-9-]+$`, and TY7 or TZ4 followed by
    the tens digit of its file.
  - **V002-REFS-RESOLVE**: every `ref` resolves to exactly one rule in any pack.
  - **V003-ONE-DESC**: exactly one non-empty `desc`.
- **M003-TENS-ENTRY**: `<entry id="TY70x" kind="tens" desc="..." label="...">` with one
  `doc_ref` to the rules file.
  - **V004-LABEL-TITLE**: `label` equals the target's `title` (E002).
- **M004-HUNDREDS-ENTRY**: `<entry id="TY7xx" kind="hundreds" desc="..." label="...">`
  with one `doc_ref` to the bucket's `index.xml`.
- **M005-CATALOG-LINE**: generated `<rule id="..." desc="..."/>`, the rule's `desc`
  verbatim.

## Testing Strategy

**Unit Test Scenarios**

- None: the ticket adds no code (ticket Testing Requirements). The probe of C006 plays
  the part of tests for the examples.

**Integration Test Scenarios**

- **I001-VALIDATE-CONTEXT**: `make validate-context` passes: schema, file and rule IDs,
  labels, refs and canonical formatting (S003; V001 to V004; E001 to E005, E008).
- **I002-CATALOG-CURRENT**: `uv run python .claude/tools/context/generate_catalog.py
  --check` exits 0 (S003, F011).
- **I003-FORMAT-IDEMPOTENT**: `make format-context` changes no file (N001).
- **I004-EXAMPLE-LINT**: the probe reports no finding on good examples (except
  `react-refresh/only-export-components` on snippets that show two files), and every lint
  rule a `tool_support` names fires on the rule's bad example or on a probe case (S005,
  N003).
- **I005-EXAMPLE-FORMAT**: `prettier --check` with the frontend's configuration passes on
  every extracted example (S005, N004).
- **I006-CATALOG-LISTS-NEW-IDS**: the catalog lists the 26 TY7xx and 16 TZ4xx rules, each
  with its one-line description (the ticket's manual test).
- **I007-REPOSITORY-CHECKS**: `make check` and `uv run pre-commit run --files ...` pass
  (S006).

**Test Data Requirements**

- **T001-EXTRACTED-EXAMPLES**: the TSX files the probe extracts into the scratchpad; they
  are regenerated on each run and never committed.

## Risk Assessment

- **R001-RULES-AHEAD-OF-CODE**: rules about libraries that are not installed yet may not
  fit once their tickets meet the real APIs. Impact: medium; probability: medium.
  Mitigation: rules state intent and exceptions; examples use documented APIs; a ticket
  that needs a change amends the rule and bumps the file's version. Related: Q005, D004.
- **R002-TOOL-CLAIMS-DRIFT**: a plugin upgrade (Dependabot) can rename or remove the rules
  named in `tool_support`. Impact: low. Mitigation: the claims were checked against the
  installed versions (I004); re-run the probe when `eslint-plugin-react-hooks` or
  `eslint-plugin-jsx-a11y` changes major version.
- **R003-PACK-SIZE**: 42 rules add context for agents. Impact: low. Mitigation: one file
  per tens and one-line catalog entries (N002).
- **R004-OVER-PRESCRIPTION**: a rule could block a reasonable design. Impact: medium.
  Mitigation: every rule has exceptions; the debatable choices (Q006, Q011) are flagged
  for the owner.
- **R005-NON-CANONICAL-XML**: hand-written XML can miss the canonical form. Impact: low.
  Mitigation: I001 and I003.

## Open Questions

All questions were decided while writing this spec (non-interactive run). Q001, Q006, Q009
and Q011 need the owner's confirmation.

### Q001-ID-RANGES-AND-GROUPS
**Question:** which IDs do the React rules take, and how are they grouped?

**Decision:** guidelines TY7xx and anti-patterns TZ4xx, the next free hundreds of the
TypeScript pack, grouped in tens by topic as in F001. The hundreds are labelled "React"
and "React Pitfalls".

**Rationale:** the ticket asks for React rules inside the TypeScript pack, in a new range
chosen here. The next free hundreds keep the existing numbering untouched and make "React"
one range to cite (`TY7xx`, `TZ4xx`). A separate pack with new prefixes (for example
RY/RZ) would split the TypeScript catalog in two, and slotting React rules into the
existing hundreds would mix topics.

**Impact:** BG-15 and BG-16 cite TY7xx and TZ4xx IDs. Room is left for later React rules:
TY708, TY709, TY716 to TY719, TY726 to TY729, TY734 to TY739, TY742 onwards, TY75x to TY79x
and TZ405 onwards. Needs the owner's confirmation, because IDs are permanent once
published.

### Q002-ONE-FILE-PER-TENS
**Question:** one file per hundreds bucket, like the existing TypeScript rules, or one per
tens?

**Decision:** one ruleset file per tens group, named `ty70x-components-and-hooks.xml` and
so on, like the Python pack's `py2xx/` and `pz2xx/`.

**Rationale:** 26 guidelines cannot share one tens group (ten IDs at most), and per-topic
files let an agent load only the topic it works on. The `README.md` 80-line target does
not apply to the XML rules (its stated exception for the coding standards); the new files
have 100 to 375 lines, against 260 for the largest existing TypeScript file, because each
rule carries a good and a bad example.

**Impact:** five files in `ty7xx/`, three in `tz4xx/`.

### Q003-RULE-ELEMENTS
**Question:** which elements does each rule carry?

**Decision:** F002: `desc`, `better` (anti-patterns), `rationale` or `why_bad`,
`when_to_use`, `exceptions`, good and bad `examples`, `related`, and a `tool_support` that
names the checking tools or says that the rule is a review check. Anti-patterns also get
`when_to_use`, phrased as when to flag them.
Code examples use `lang="tsx"`. No `keywords` (no rule in any pack uses them, and the
catalog only shows `desc`). New files have no `source` attribute.

**Rationale:** the brief asks for desc, why, when to use, exceptions and good and bad
examples on every rule; the order follows the schema's `rule_t`. The `source` attributes
of the existing files name Markdown files from an earlier migration that no longer exist;
new files have no such source.

**Impact:** every rule has the same shape, which makes the pack predictable to parse and
to read.

### Q004-INLINE-CODE-SPANS
**Question:** `.claude/context/AGENTS.md` says "Never use backticks inside XML to denote
code", yet every existing rule uses backticks around identifiers in its prose. Which wins?

**Decision:** code examples go only in `<code><![CDATA[...]]></code>`; short identifiers
in prose keep backticks, as in the rest of the pack.

**Rationale:** the sentence sits under "Code examples", and the update-context skill says
the same thing about code blocks ("Code blocks: ... (never backticks)"). Dropping
backticks from the new rules alone would make them inconsistent with the 389 existing
rules, whose prose marks identifiers with backticks in every language pack.

**Impact:** none on the tools; descriptions read the same way across the pack.

### Q005-STACK-NOT-YET-INSTALLED
**Question:** may rules name libraries that are not installed yet (TanStack Router and
Query, Zustand, React Aria Components, Motion, React Hook Form, MSW)?

**Decision:** yes. They are the approved stack (blueprint, Technology Stack; build plan),
and BG-15 to BG-28 need the rules before they install them. Examples use the libraries'
documented APIs; `tool_support` only names installed tooling, and says when a check is a
review check.

**Rationale:** rules that wait for the libraries would arrive after the code they should
shape; the ticket blocks BG-15 and BG-16 for that reason.

**Impact:** R001: tickets that install a library check its rules against the real API and
amend them if needed.

### Q006-SUSPENSE-FIRST-LOADING
**Question:** how do components load REST data: `useQuery` with loading and error branches
in each component, or Suspense?

**Decision:** Suspense first (TY733): route loaders prefetch with
`queryClient.ensureQueryData(options)`; components read with `useSuspenseQuery(options)`;
each route and each independently loading region has a `Suspense` fallback and an error
boundary (TY732). `useQuery` with explicit states stays for optional or dependent data and
for background refresh indicators. Live match state from the WebSocket is never
suspended: the game room shows the session's connection state itself.

**Rationale:** data is always present in the component (no `undefined` branches with
`exactOptionalPropertyTypes`), loaders start requests in parallel instead of in a
render waterfall, and loading UI is decided in a few places. The ticket brief asks for
Suspense to be covered.

**Impact:** BG-26 sets up route loaders, the router's `pendingComponent` and
`errorComponent`, and the shared error boundary. Needs the owner's confirmation.

### Q007-ONE-CLASS-COMPONENT
**Question:** functional components only, yet React has no hook that catches render
errors. How are error boundaries written?

**Decision:** one shared `ErrorBoundary` class component in `src/shared` is the only class
component (TY700, TY732); route-level errors use TanStack Router's `errorComponent`. No
`react-error-boundary` dependency.

**Rationale:** the class is about thirty lines, and the brief says to install nothing
new; one well-tested class keeps the exception visible and contained.

**Impact:** BG-15 or BG-26, whichever renders data first, adds the class with its tests.

### Q008-COMPONENT-RETURN-TYPES
**Question:** TY101 asks for return types on exported functions; must components declare
theirs?

**Decision:** components may leave their return type inferred, as `App` does; exported
hooks and other exported functions annotate theirs (TY101, TY704).

**Rationale:** a component always returns JSX, so the annotation adds noise without
protecting an interface; a hook's return type is its interface.

**Impact:** stated in TY700's exceptions.

### Q009-LINT-GAPS
**Question:** the probe shows checks the lint set-up does not make. What do the rules do
about them?

**Decision:** say so in the rules, and propose closing the most important gap later:
- `eslint-plugin-boundaries` checks imports between the `src/` layers but not npm
  packages, so React or I/O inside `src/domain` passes lint: TY705 makes it a review
  check. Follow-up: a `no-restricted-imports` block for `src/domain/**` (React, React DOM
  and network libraries) in `frontend/eslint.config.js`, in BG-15 or a small `conf/`
  ticket.
- `jsx-a11y` ignores click handlers on SVG elements: TZ422 names SVG shapes explicitly.
- `react-hooks/immutability` catches assignments to props and state but not mutating calls
  such as `push` or `sort`: TZ403 relies on `readonly` types for those (TY300).
- `react-hooks/static-components` catches a nested component rendered directly, but not
  one rendered inside a `map` callback: TZ401 says so.
- `react-hooks/preserve-manual-memoization` is enabled but fired on none of the probe's
  cases (stale and over-specific dependency lists, memoised values mutated later), so no
  rule relies on it; `exhaustive-deps` is the check that catches stale memoisation.
- An icon button without a name passes lint (`control-has-associated-label` is not in
  `jsx-a11y`'s strict set): TY722 relies on axe and on role-and-name queries in tests.

**Rationale:** the ticket changes the standards pack and `frontend.md`, not the ESLint
configuration; stating the gaps keeps `tool_support` honest (N003).

**Impact:** a follow-up for the owner (the `no-restricted-imports` guard).

### Q010-FRONTEND-RULES-EDIT
**Question:** how much of `.claude/rules/frontend.md` changes?

**Decision:** two bullets. "Classes for services, functions for components" names the
React ranges and the key IDs (TY702, TY703, TY710, TY714, TY720 to TY725) instead of
"stay idiomatic"; the Tests bullet adds TY740 and TY741 next to Z300 and TY604.

**Rationale:** the file is a short, path-scoped summary loaded for every frontend change;
the catalog holds the details.

**Impact:** a two-line diff.

### Q011-STORE-OWNERSHIP
**Question:** who creates the Zustand vanilla stores, and how do components reach them?

**Decision:** each store belongs to the service that keeps its invariants (`GameSession`
owns the match store, `WsClient` its connection status) or, for client preferences, to a
small preferences service. Services are created once in the composition root (`src/app`,
called from `main.tsx`), or, for one screen's lifetime, with `useState(() => new ...)`
and connected in an effect; they reach components through React context, never as
module-level singletons (TY712, TZ421, TY305).

**Rationale:** the blueprint names Zustand vanilla stores and service classes; this
decides how they meet. Context keeps services injectable in tests (Y103), and owner
methods keep the update rules (`seq` order, duplicates) in one place.

**Impact:** BG-26 builds `WsClient`, `GameSession` and their providers this way. Needs the
owner's confirmation.

### Q012-REDUCED-MOTION-AND-SPEED
**Question:** may the in-app animation speed setting turn motion back on when the system
asks for reduced motion?

**Decision:** no. The system preference wins; the speed setting scales or turns off what
remains (TY725).

**Rationale:** the blueprint requires reduced motion to be respected; a setting that
overrides it would defeat it for players who set it once for every application.

**Impact:** BG-28 applies the setting after the system preference.
