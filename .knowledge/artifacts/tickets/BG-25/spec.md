# Spec: Contract export and TypeScript client generation

**File:** `.knowledge/artifacts/tickets/BG-25/spec.md`
**Task ID:** BG-25
**Created:** 2026-12-24
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `conf/BG-25-contract-codegen`, uncommitted; Q005,
Q006, Q007, Q008 and Q011 are worth the owner's confirmation)

---

## Overview

- **Summary.** Close the loop between Python and TypeScript (ADR-006):
  - `export-contracts`, a console script of `backgammon-server`, writes
    `contracts/openapi.json`: the REST document of the app uvicorn serves, with every
    schema of the wire protocol added to its `components` (the WebSocket unions
    `ClientMessage`, `ServerMessage` and `MatchEvent`, and everything they use), as
    canonical text;
  - `@hey-api/openapi-ts`, pinned at 0.99.0 and configured in
    `frontend/openapi-ts.config.ts`, generates the typed SDK (whose responses are parsed
    with Zod), the Zod schemas and the TanStack Query options into
    `frontend/src/shared/api/generated/`; the output is committed and never edited by
    hand;
  - `make gen-types` regenerates both; `make check-types` regenerates both into a
    temporary folder and fails, saying what to run, when the working tree differs;
    `make check` runs it, and a path-filtered `contracts` job in `ci.yml` feeds `ci-ok`;
  - Vitest validates every golden protocol fixture with the generated Zod schema its
    `schema` field names, and broken copies built in the test fail;
  - a small hand-written layer in `src/shared/api/`: `parseWire`, which validates a
    value with a generated schema and returns a read-only result or readable issues, and
    branded ids (`MatchId`, `UserId`, `CommandId`, `TurnId`, `PlayId`) whose guards use
    the generated schemas (TY107). BG-26 builds `WsClient` and `GameSession` on them.
- **Problem.** BG-19 defined the wire models and BG-23 serves the REST document, but
  nothing turns them into TypeScript: BG-26 would type the messages by hand, and a
  mismatch would only show at runtime, as a field that is quietly `undefined`
  (ADR-006, Context).
- **Goals.**
  - One command regenerates the contract and the client; both are deterministic.
  - CI fails when what is committed differs from what the sources produce.
  - The generated code compiles under the project's strict TypeScript, and the app
    reads it under the full strictness.
  - pytest and Vitest accept the same golden fixtures.

## Success Criteria

- **S001-EXPORT**: an `export-contracts` command writes a deterministic
  `contracts/openapi.json` that includes the WebSocket message unions (AC 1).
- **S002-GENERATION**: `@hey-api/openapi-ts`, at an exact pinned version, generates the
  SDK, the Zod schemas and the Query options into `frontend/src/shared/api/generated/`;
  the output is committed and marked `linguist-generated` in `.gitattributes` (AC 2).
- **S003-MAKE-TARGETS**: `make gen-types` regenerates everything, and
  `make check-types` fails when regenerating would change committed files (AC 3).
- **S004-CI-JOB**: `ci.yml` gains a path-filtered contract-drift job that feeds `ci-ok`
  (AC 4).
- **S005-FIXTURES-IN-VITEST**: Vitest validates the golden protocol fixtures with the
  generated Zod schemas (AC 5).
- **S006-HANDS-OFF**: generated files are never edited by hand, are excluded from the
  linters and from coverage, and are still type-checked by `tsc` (AC 6).
- **S007-GREEN-AND-DOCUMENTED**: how to regenerate is documented (the daily workflow,
  `frontend/README.md`, the `AGENTS.md` quick reference, the Wire protocol chapter);
  `make check`, `make docs`, `uv run lint-imports` and `pre-commit` on every changed
  file pass; the coverage gates hold; the drift check is shown failing once (DoD).

## Requirements Analysis

**Functional Requirements**

- **F001-EXPORT-COMMAND**: `export-contracts [PATH]` writes the contract to `PATH`,
  `contracts/openapi.json` by default, relative to the working directory (the
  repository root, where `make` runs it). A path whose folder does not exist is refused
  with exit status 2 and a message saying to run from the repository root or to name
  the file; nothing is written. On success it prints one line: the file, the number of
  paths and the number of schemas (Q001).
- **F002-CONTRACT-DOCUMENT**: the document is the REST document of
  `create_app(environ={})`, unchanged, with every schema of
  `json_schemas(ref_template="#/components/schemas/{model}")` added to
  `components.schemas`. A name that both define must have the same definition, or the
  export fails with `ContractError` naming it. Nothing else is added (Q002).
- **F003-CANONICAL-TEXT**: keys sorted at every level, two-space indents, UTF-8 text
  without escapes, LF line ends and exactly one final newline. The text depends on the
  sources only: no clock, random value, path or environment variable reaches it
  (Q003).
- **F004-GENERATOR**: `@hey-api/openapi-ts` 0.99.0, an exact dev dependency, configured
  in `frontend/openapi-ts.config.ts`: input `../contracts/openapi.json`, output
  `src/shared/api/generated`, no tsconfig lookup, a header line that says to regenerate
  with `make gen-types`, and the plugins `@hey-api/client-fetch` (bundled in the output),
  `@hey-api/typescript`, `@hey-api/sdk`, `zod` and `@tanstack/react-query`.
  `npm run gen:api` runs it without a log file; the variables `GEN_API_INPUT` and
  `GEN_API_OUTPUT`, when set, replace the input and the output folder (Q005).
- **F005-RUNTIME-DEPENDENCY**: `@tanstack/react-query` 5.108.7, an exact runtime
  dependency, which the Query options import. No HTTP client package: the generator
  bundles its fetch client in the output (Q005, Q006).
- **F006-RESPONSE-VALIDATION**: every SDK function parses the response body with the
  operation's generated Zod schema before returning it; a body that does not match
  becomes the call's error, never data (TY405, Q005).
- **F007-GEN-TYPES**: `make gen-types` runs the export, then the generator (Q009).
- **F008-CHECK-TYPES**: `make check-types` exports and generates into a temporary
  folder, compares with `contracts/openapi.json` and the generated folder, prints the
  differences, and fails with a message that says to run `make gen-types` and commit
  the result. It never writes in the working tree, and `make check` runs it (Q009).
- **F009-CI-JOB**: `ci.yml`'s `changes` job gains a `contracts` filter (the shared
  files, `backend/protocol/**`, `backend/server/**`, `contracts/**`, the generator
  config, the generated folder, `frontend/package.json`, `frontend/package-lock.json`
  and `uv.lock`); a `contracts` job runs `make check-types` when it matches, and
  `ci-ok` needs it. The token stays read-only (Q010).
- **F010-TYPE-CHECKED-OUTPUT**: the generated folder is its own TypeScript project,
  `tsconfig.generated.json`, with the app's compiler options except
  `exactOptionalPropertyTypes`; the app project excludes the folder and references the
  project, so `tsc -b` checks the generated code, and the app reads its declarations
  under the full strictness (Q007).
- **F011-LINTERS-AND-COVERAGE**: ESLint and Prettier ignore the generated folder
  (already listed by BG-5), Vitest's coverage excludes it, and the repository's
  whitespace hooks find nothing to change in it (Q011).
- **F012-WIRE-PARSER**: `parseWire(schema, value)` parses an unknown value with a
  generated Zod schema and returns `{ ok: true, value }` or `{ ok: false, issues }`,
  each issue a path and a message; `formatWireIssue` writes an issue on one line
  (Q012).
- **F013-BRANDED-IDS**: `MatchId`, `UserId`, `CommandId`, `TurnId` and `PlayId`, each
  with a guard (`isMatchId`, …) that accepts exactly what the generated schema of its
  wire type accepts, and a mapper (`toMatchId`, …) that brands a field of a parsed
  value, or throws `RangeError` (Q012).
- **F014-FIXTURE-VALIDATION**: Vitest reads `contracts/fixtures/protocol-messages.json`
  through a loader in `src/fixtures/`, and checks that every fixture parses with the
  generated schema its `schema` names, losing nothing; that the fixtures hold every
  message and event type the generated unions know; and that copies broken in the test
  are refused (Q013).
- **F015-PYTEST-DRIFT-TEST**: a pytest test fails when the committed
  `contracts/openapi.json` differs from a fresh export, and says to run
  `make gen-types` (Q009).
- **F016-IMPORT-CONTRACT**: the server's layers contract puts `contracts` on top of
  `main`, so that nothing below it imports the export (Q001).
- **F017-DOCS**: how to regenerate the contract and the client in the daily-workflow
  page and `frontend/README.md`; `make gen-types` and `make check-types` in the
  `AGENTS.md` quick reference; a short section in the Wire protocol chapter; the
  `contracts/` README and rule, and the server's README (Q015).

**Non-Functional Requirements**

- **N001-DETERMINISM**: the export writes the same bytes in every run, process and hash
  seed, whatever `BG_` variables are set; the generator writes the same files whatever
  its output folder.
- **N002-NO-SIDE-EFFECTS**: the export builds the app without serving it; it starts no
  child process and raises no warning, even with warnings as errors; `make check-types`
  writes nothing in the working tree (Q004).
- **N003-SUPPLY-CHAIN**: every npm package added was released at least 14 days before
  2026-12-24; direct dependencies are pinned exactly; the lockfile gains only them and
  their dependencies; `npm audit` stays clean (Q006).
- **N004-STRICT-TYPES**: mypy `--strict` with no `Any` in the module's signatures
  (PY109); `tsc` strict for the app, with `noUncheckedIndexedAccess` and
  `exactOptionalPropertyTypes`; no `as` on wire data (TZ103).
- **N005-LAYERING**: import-linter keeps the server's layers; `eslint-plugin-boundaries`
  keeps `src/fixtures` out of production code.
- **N006-COVERAGE**: the server package stays at 100% line and branch coverage; the new
  files of `src/shared` at 100% of lines and functions; the gates hold.
- **N007-CI-COST**: the contract job runs only when its paths change, and takes about a
  minute (two installs and two generations).
- **N008-DOCSTRINGS**: reStructuredText docstrings on the new Python names (PY400 to
  PY405), TSDoc on the new TypeScript exports; `make docs` builds with warnings as
  errors.

**Dependencies**

- **D001-BG-19**: `json_schemas(ref_template=...)` (71 definitions: the three unions,
  the REST bodies, every model and named type), the closed, strict models, and
  `contracts/fixtures/protocol-messages.json` (48 fixtures, each naming its schema).
- **D002-BG-23**: `main.create_app(environ)`, whose OpenAPI 3.1.0 document has the five
  operations (`check_health`, `create_guest_session`, `read_me`, `start_match`,
  `load_match`), the `SessionCookie` scheme and 26 component schemas byte-identical to
  the protocol's (its test I007).
- **D003-PACKAGES**: `@hey-api/openapi-ts` 0.99.0 (dev) and `@tanstack/react-query`
  5.108.7 (runtime), with their dependencies (Q006).
- **D004-SHARED-FILES**: open pull requests edit the same files: BG-18 (#35) `ci.yml`,
  `dependabot.yml`, the `Makefile`, the daily-workflow page, `AGENTS.md` and
  `frontend/README.md`; BG-22 (#36) `main.py`, `api/app.py`, the root `pyproject.toml`,
  `backend/server/pyproject.toml` and the server's README; BG-31 (#37) `backend/ai`.
  This ticket edits neither `main.py`, `api/` nor `backend/ai/`, and places each shared
  edit away from theirs (R005).
- **D005-DOWNSTREAM**: BG-24 adds messages to the protocol and regenerates; BG-26 builds
  `WsClient`, `GameSession` and the REST calls on the generated client, `parseWire` and
  the brands; BG-27 walks `PlayGraphView`s that the generated schemas parse.

**Edge Cases**

- **E001-MISSING-FOLDER**: `export-contracts out/openapi.json` where `out/` does not
  exist exits 2 with a message naming the folder, and writes nothing.
- **E002-CONFLICTING-SCHEMA**: a schema the REST document and the protocol define
  differently stops the export with `ContractError` naming it; nothing is written. A
  REST body's field with a default does it: FastAPI leaves out `"default": null`, which
  the protocol's export keeps; the protocol's rule (every key present, no default)
  avoids it.
- **E003-NO-COMPONENTS**: a REST document without `components` or without schemas gets
  them; `components` or `components.schemas` that is not an object is a
  `ContractError`.
- **E004-CHANGED-MODEL**: a model or route changed without regenerating makes
  `make check-types`, the pytest drift test and the CI job fail.
- **E005-HAND-EDIT**: a hand edit in the generated folder or in
  `contracts/openapi.json` makes `make check-types` fail.
- **E006-STALE-OR-MISSING-FILE**: a generated file the generator no longer writes, or
  one missing from the tree, makes `make check-types` fail.
- **E007-ENVIRONMENT**: `BG_` variables, even invalid ones such as
  `BG_COOKIE_SECURE=maybe`, change nothing in the export.
- **E008-UNKNOWN-FIELD**: a generated Zod schema drops a field it does not know instead
  of refusing it (Q011); the fixture test checks that no fixture loses a field.
- **E009-DEADLINE-OFFSETS**: a `deadline` ending in `Z` or in an offset such as
  `+01:00` parses; one without a time zone does not (Q005).
- **E010-NULL-VERSUS-MISSING**: `null` parses where the contract allows it; a missing
  key never does.
- **E011-INVALID-IDS**: a version 4 or upper-case command id, an identifier with a space
  or of 65 characters, a negative or fractional turn or play id are refused by the
  generated schemas and by the guards.

**Out of Scope**

- The WebSocket endpoint, its close codes and any new message (BG-24).
- `WsClient`, `GameSession`, the router and providers, the domain message types and the
  real REST calls (BG-26); `MoveGraph` (BG-27).
- Serving the WebSocket schemas in `/api/v1/openapi.json` (Q002).
- An AsyncAPI document (ADR-006, alternatives).
- Generated schemas for the board fixture files (Q014).
- The Python bot SDK's models (M3).

## Technical Approach

- **Strategy.** Test-first (Y415), backend then frontend:
  1. the export module, its tests (pure merge and rendering, the real document, the
     command in process and in fresh processes, the committed file), the console script
     and the layers contract;
  2. the generator, its configuration and the committed output; the TypeScript project
     that type-checks it; the coverage exclusion;
  3. the wire parser and the branded ids, then the fixture test, each test written
     first;
  4. `make gen-types`, `make check-types` and `make check`; the CI job; the drift check
     shown failing on a deliberately changed model, in a scratch copy;
  5. the documents, then the full validation.
- **Technology.**
  - Python 3.13 standard library (`argparse`, `json`, `pathlib`) and Pydantic's
    `JsonValue` type.
  - `@hey-api/openapi-ts` 0.99.0, the latest release: four plugins and its bundled
    fetch client cover the SDK, the Zod schemas and the Query options from one
    configuration (ADR-006).
  - Zod 4 (already a dependency); TanStack Query 5.
  - GNU Make, `diff` and `mktemp` for the drift check.
- **Integration points.**
  - `backend/server/src/backgammon_server/contracts.py` (new) and
    `backend/server/tests/test_contracts.py` (new); `backend/server/pyproject.toml`
    (`[project.scripts]`); the root `pyproject.toml` (the layers contract).
  - `contracts/openapi.json` (new, generated).
  - `frontend/openapi-ts.config.ts`, `frontend/tsconfig.generated.json` (new);
    `frontend/package.json` and `package-lock.json`, `tsconfig.json`,
    `tsconfig.app.json`, `tsconfig.node.json`, `vite.config.ts`.
  - `frontend/src/shared/api/generated/**` (new, generated);
    `frontend/src/shared/api/{wire,wire-ids,index}.ts` and their tests;
    `frontend/src/fixtures/protocol-fixtures.ts`.
  - `Makefile`, `.github/workflows/ci.yml`.
  - Documents: `.knowledge/00-getting-started/03-daily-workflow.md`,
    `.knowledge/02-protocol/01-overview.md`, `.knowledge/02-protocol/04-rest-api.md`,
    `frontend/README.md`, `AGENTS.md`, `contracts/README.md`,
    `.claude/rules/contracts.md`, `backend/server/README.md`.

### Related ADRs

- `ADR-006 - Contract code generation` (the decision this ticket carries out: one
  source, one document, a generated client, committed outputs, validation at the
  boundary, a drift check, shared fixtures)
- `ADR-005 - Real-time protocol` (the messages the document carries)
- `ADR-002 - Layering and package boundaries` (the export sits on top of the
  composition root; generated DTOs are mapped in `src/shared`)
- `ADR-001 - Toolchain and workspace` (the two toolchains the drift check spans)
- No new ADR: the generator's configuration and the type-checking split apply ADR-006
  and are recorded below (Q005, Q007).

### Code Quality Considerations (Coding Standards IDs)

- **General:**
  - Y100-SINGLE-RESPONSIBILITY: the export assembles and writes the document, the
    generator writes the client, the Makefile compares; the wire parser validates and
    the brand module brands.
  - Y102-SEPARATION-OF-CONCERNS: the merge and the rendering are pure functions; only
    `main` touches the file system and the console.
  - Y300 to Y304 (names, comments that say why), Y404-PARAMETRIZE,
    Y406-INTEGRATION-TESTS, Y415-TDD, Y416-TEST-COVERAGE.
- **Anti-patterns avoided:** Z113-SPECULATIVE-GENERALITY (no domain message types, no
  hand-written client: BG-26 adds what it uses), Z200-LEAKY-ABSTRACTION (generated DTOs
  are branded in `src/shared`, never inside the generated folder),
  Z300-TESTING-IMPLEMENTATION (tests assert files, documents and parse results),
  Z303-OVER-MOCKING (the real app, the real protocol and the real fixtures; no mock).
- **Python:** PY101-PRECISE-TYPES and PY109-AVOID-ANY (`JsonValue`, not `Any`),
  PY111-TYPE-NARROWING (`isinstance` on the document's objects), PY118-STRICT-MODE,
  PY201-PUBLIC-API (`__all__`), PY302-PURE-FUNCTIONS, PY400 to PY405 (docstrings),
  PY501-EXCEPTION-HIERARCHY (`ContractError`), PY513-ERROR-MESSAGES.
- **TypeScript:** TY100-STRICT-MODE, TY101-EXPLICIT-RETURN-TYPES,
  TY106-DISCRIMINATED-UNIONS (the generated unions keep `type`), TY107-BRANDED-TYPES,
  TY109-AVOID-ENUMS (closed sets are generated as unions of literals),
  TY201-EXPLICIT-EXPORTS, TY203-TYPE-ONLY-IMPORTS, TY300-READONLY-BY-DEFAULT,
  TY403-RESULT-TYPE, TY404-TYPE-GUARDS, TY405-VALIDATE-BOUNDARIES,
  TY605-PARAMETERIZED-TESTS; avoided: TZ100-OVERUSE-ANY and
  TZ103-UNSAFE-TYPE-ASSERTION (wire data is parsed, never cast).

## Detailed Component Design

- **C001-CONTRACT-EXPORT**: `backgammon_server/contracts.py`, the export.
  - **A001-CONTRACT-DOCUMENT**: `contract_document(rest: Mapping[str, JsonValue],
    schemas: Mapping[str, JsonValue]) -> dict[str, JsonValue]`: a deep copy of `rest`
    with every entry of `schemas` in `components.schemas` (L001); the arguments are
    left unchanged.
  - **A002-OPENAPI-DOCUMENT**: `openapi_document() -> dict[str, JsonValue]`:
    `contract_document(create_app(environ={}).openapi(),
    json_schemas(ref_template=SCHEMA_REF_TEMPLATE))`.
  - **A003-RENDER-DOCUMENT**: `render_document(document: Mapping[str, JsonValue]) ->
    str`: `json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"`.
  - **A004-EXPORT-CONTRACTS**: `main(argv: Sequence[str] | None = None) -> int`, the
    console script `export-contracts`: parses `[PATH]` with `argparse`, refuses a
    missing folder (`parser.error`, exit 2), writes `render_document(document)` with
    UTF-8 and `newline="\n"`, prints `Wrote <path>: <n> paths, <m> schemas.` and
    returns 0.
  - Constants: `SCHEMA_REF_TEMPLATE: Final = "#/components/schemas/{model}"`,
    `DEFAULT_CONTRACT_PATH: Final = Path("contracts/openapi.json")`.
  - **L001-MERGE**: copy `rest` (a JSON round trip, which also checks that it is JSON);
    take `components` (create it when absent; `ContractError` if it is not an object),
    then its `schemas` (likewise); for each name and schema of the protocol, in order:
    if the name is present with another definition, raise `ContractError(f"the REST
    document and the protocol define the schema {name} differently")`; otherwise set
    it.
  - Errors: `ContractError(ValueError)`, with a message that names the schema or the
    field.
  - **Follows:** Y102, PY109, PY111, PY302, PY501, PY513. **Avoids:** Z200 (no engine
    or application value in the document), PZ201 (no global state).

- **C002-SERVER-PACKAGING**:
  - `backend/server/pyproject.toml`: `[project.scripts] export-contracts =
    "backgammon_server.contracts:main"`, placed after the deptry table, away from
    BG-22's edits.
  - Root `pyproject.toml`: the layers contract becomes `contracts`, then `main`, then
    `api | infrastructure`, then `application` (F016).

- **C003-GENERATOR-CONFIG**: `frontend/openapi-ts.config.ts` (default export, as config
  files may), `defineConfig({ input, output: { path, tsConfigPath: null, header },
  plugins })`, where `input` and `path` default to `../contracts/openapi.json` and
  `src/shared/api/generated` and come from `GEN_API_INPUT` and `GEN_API_OUTPUT` when
  those are set (the generator's own `--input` and `--output` flags would replace the
  whole `output` object, header included); `package.json` script
  `"gen:api": "openapi-ts --no-log-file"`; `tsconfig.node.json` includes the config
  file, so ESLint and `tsc` check it.
  - Plugins: `@hey-api/client-fetch`; `@hey-api/typescript`; `{ name: "@hey-api/sdk",
    validator: { response: "zod" } }`; `{ name: "zod", dates: { offset: true } }`;
    `@tanstack/react-query`.

- **C004-GENERATED-CLIENT**: `frontend/src/shared/api/generated/` (18 files, 111,144
  bytes), each file starting with the generator's notice and the line
  `// Regenerate it with \`make gen-types\`; never edit it by hand (ADR-006).`:
  - `types.gen.ts`: a type per schema and per operation (`…Data`, `…Responses`,
    `…Errors`); unions stay discriminated on `type`;
  - `zod.gen.ts`: a `z…` schema per component (`zClientMessage`, `zServerMessage`,
    `zMatchEvent`, `zCommandId`, …) and per operation (`zStartMatchBody`,
    `zLoadMatchPath`, `z…Response`);
  - `sdk.gen.ts`: `checkHealth`, `createGuestSession`, `readMe`, `startMatch`,
    `loadMatch`, each with its response validator;
  - `@tanstack/react-query.gen.ts`: `checkHealthOptions`, `readMeOptions`,
    `loadMatchOptions` (with their query keys), `createGuestSessionMutation`,
    `startMatchMutation`;
  - `client.gen.ts`, `client/`, `core/`: the bundled fetch client; `index.ts`.

- **C005-TYPE-CHECKING**:
  - `frontend/tsconfig.generated.json` (new): `composite`, `emitDeclarationOnly` into
    `node_modules/.tmp/generated-api`, the app's options with
    `exactOptionalPropertyTypes: false`, `types: []`, and `include` the generated
    folder.
  - `tsconfig.app.json`: `exclude` the generated folder; `references` the new project.
  - `tsconfig.json`: references the new project too.

- **C006-WIRE-PARSER**: `frontend/src/shared/api/wire.ts`.
  - **A005-PARSE-WIRE**: `parseWire<T>(schema: z.ZodType<T>, value: unknown):
    WireParseResult<T>`.
  - **A006-FORMAT-WIRE-ISSUE**: `formatWireIssue(issue: WireIssue): string`, `<path>:
    <message>`.
  - Types: `WireIssue`, `WireParseResult<T>` (M003, M004).
  - Paths: keys joined by dots, indexes in brackets (`state.game.dice[1]`), `value` for
    the root; every issue Zod finds is reported, in its order.
  - **Follows:** TY101, TY300, TY403, TY405. **Avoids:** TZ103.

- **C007-BRANDED-IDS**: `frontend/src/shared/api/wire-ids.ts`.
  - **A007-ID-GUARDS**: `isMatchId(value: unknown): value is MatchId`, and `isUserId`,
    `isCommandId`, `isTurnId`, `isPlayId`: each is the generated schema's
    `safeParse(value).success` (`zIdentifier` for match and user ids, `zCommandId`,
    `zTurnId`, `zPlayId`).
  - **A008-ID-MAPPERS**: `toMatchId(value: string): MatchId`, `toUserId`,
    `toCommandId` (strings) and `toTurnId`, `toPlayId` (numbers): the value, branded,
    or `RangeError` naming the kind of id and the value.
  - **Follows:** TY107, TY404. **Avoids:** TZ103 (guards, not assertions).

- **C008-API-BARREL**: `frontend/src/shared/api/index.ts` exports C006 and C007; the
  generated folder stays reachable by path for the code that adapts it.

- **C009-PROTOCOL-FIXTURES-LOADER**: `frontend/src/fixtures/protocol-fixtures.ts`.
  - Loads `../../../contracts/fixtures/protocol-messages.json` with Vite's eager glob
    import, as `golden-fixtures.ts` does.
  - Parses the file's own format with a small Zod schema (M006): `format`, `version`,
    `protocol_version`, and fixtures with `id`, `description`, `schema` and `value`
    (`unknown`); importing it fails loudly on a bad file.
  - Exports `PROTOCOL_FIXTURES` (read-only).

- **C010-MAKE-TARGETS**: in the `Makefile`, a block after `typecheck-frontend`:
  - `CONTRACT := contracts/openapi.json` and
    `GENERATED_API := $(FRONTEND)/src/shared/api/generated`;
  - `gen-types` (F007) and `check-types` (F008, L002), with their own `.PHONY` line
    (BG-18 rewrites the main one);
  - `check: lint typecheck test validate-context check-types`.
  - **L002-CHECK-TYPES**: `tmp=$(mktemp -d)`, removed on exit; `uv run export-contracts
    $tmp/openapi.json`; `GEN_API_INPUT=$tmp/openapi.json GEN_API_OUTPUT=$tmp/generated
    npm --prefix frontend run gen:api`; `diff -ru` of the committed file, then of the
    committed folder, against the fresh ones (both run, so both diffs print); on any
    difference, the message and exit 1; otherwise one line saying both are up to date.

- **C011-CI-JOB**: in `.github/workflows/ci.yml`:
  - `changes` gains the `contracts` output and filter (F009), after the `context`
    filter;
  - a `contracts` job, "Contract drift (export, codegen)", after `context`: checkout,
    `astral-sh/setup-uv@v7` with its cache, `uv sync --locked`, `actions/setup-node@v4`
    with `.node-version` and the npm cache, `npm ci --prefix frontend`,
    `make check-types`;
  - `ci-ok` needs `[changes, backend, frontend, context, contracts]`.

## Data Model

- **M001-CONTRACT-DOCUMENT**: OpenAPI 3.1.0; `info` (title "Backgammon AI", the
  server's version, the description); the five paths of BG-23; `tags`;
  `components.securitySchemes.SessionCookie`; `components.schemas`, 71 definitions: the
  26 the REST routes use and the 45 more that the WebSocket unions use.
  - **V001-SCHEMAS-AGREE**: a schema both sources define is the same JSON value.
  - **V002-REFERENCES-RESOLVE**: every `$ref` names a schema of `components.schemas`.
- **M002-CANONICAL-TEXT**: about 64 KB, ASCII today; keys sorted; arrays in their
  original order (`oneOf`, `required`, `enum`).
- **M003-WIRE-PARSE-RESULT**: `{ readonly ok: true; readonly value: T } |
  { readonly ok: false; readonly issues: readonly WireIssue[] }`.
- **M004-WIRE-ISSUE**: `{ readonly path: string; readonly message: string }`.
- **M005-BRANDED-IDS**: `type MatchId = string & { readonly [matchIdBrand]: true }`,
  likewise `UserId` and `CommandId`; `TurnId` and `PlayId` brand `number`; each brand is
  a `declare const …: unique symbol`.
  - **V003-ID-FORMATS**: from the generated schemas: an identifier has 1 to 64
    characters of `[A-Za-z0-9_-]`; a command id is a lower-case UUIDv7 with hyphens; a
    turn id and a play id are integers from 0.
- **M006-PROTOCOL-FIXTURE-FILE**: `{ format: "backgammon-protocol-fixtures", version: 1,
  protocol_version: integer ≥ 1, note?: string, fixtures: [{ id: kebab-case, description,
  schema, value }] }` (`contracts/README.md`); readers ignore unknown fields.
- **Immutability.** The export's functions return new values and leave their arguments
  unchanged; the parser's results, the issues and the loader's fixtures are typed
  read-only (TY300). The parsed values keep the generated types; BG-26's domain types
  are read-only.

## Testing Strategy

**Unit Test Scenarios**

- **U001-MERGE-ADDS-SCHEMAS**: `contract_document` adds every protocol schema, keeps
  every other part of the REST document, and changes neither argument (F002, A001).
- **U002-MERGE-SAME-DEFINITION**: a schema both define identically appears once,
  unchanged (V001).
- **U003-MERGE-CONFLICT**: a schema defined differently raises `ContractError` naming it
  (E002).
- **U004-MERGE-MISSING-AND-WRONG-PARTS**: no `components`, or no `schemas`, are created;
  `components` or `schemas` that is not an object raises `ContractError` (E003).
- **U005-CANONICAL-TEXT**: keys sorted at every level, two-space indents, non-ASCII
  text kept, one final newline (F003).
- **U006-WIRE-PARSER**: a valid value parses to an equal value, and a union narrows by
  its `type`; an invalid one gives issues whose paths name the field (`cmd_id`, `type`,
  `dice[1]`, `nodes[0].dice_left[1]`, `value` for the root) with Zod's message, every
  faulty field reported; `formatWireIssue` (F012).
- **U007-ID-GUARDS-AND-MAPPERS**: each guard accepts ids in the formats the golden
  fixtures use and refuses the invalid ones of E011 and other types; each mapper brands
  a valid value and throws `RangeError` naming the kind and the value for an invalid
  one (F013). The fixture test maps the ids of real fixtures (I006).

**Integration Test Scenarios**

- **I001-REAL-DOCUMENT**: `openapi_document()` is OpenAPI 3.1.0 with BG-23's five
  operations and the `SessionCookie` scheme, holds every protocol schema (the unions
  `ClientMessage`, `ServerMessage` and `MatchEvent` with their `type` discriminators),
  keeps the REST schemas unchanged, and every `$ref` resolves (F002, V002).
- **I002-COMMAND-IN-PROCESS**: `main([path])` writes `render_document(openapi_document())`
  and prints its summary; a second run writes the same bytes; the default path is
  `contracts/openapi.json` under the working directory; a missing folder exits 2 with
  its message and writes nothing; `BG_` variables, even invalid, change nothing; no
  child process is left (F001, E001, E007, N002).
- **I003-COMMAND-IN-FRESH-PROCESSES**: the installed `export-contracts`, run twice with
  `PYTHONHASHSEED` 0 and 4242 and `PYTHONWARNINGS=error`, exits 0 with nothing on
  stderr, and both files are byte-identical to the in-process export (N001, N002).
- **I004-COMMITTED-CONTRACT**: the committed `contracts/openapi.json` equals a fresh
  export, or the test fails saying to run `make gen-types` (F015, E004).
- **I005-FIXTURES-PARSE**: every golden fixture parses with the generated schema its
  `schema` names, and the parsed value equals the fixture (nothing dropped) (F014,
  S005).
- **I006-FIXTURES-COVER-THE-UNIONS**: every `type` of `zClientMessage`, `zServerMessage`
  and `zMatchEvent` appears in the fixtures; every schema a fixture names is known; the
  fixtures speak the protocol version the generated `hello` accepts; and their match,
  user, command, turn and play ids map to their branded types (F013, F014).
- **I007-BROKEN-COPIES**: copies of fixtures broken in the test are refused, at the
  broken field: an unknown message type; a missing key; `null` where it is not allowed;
  a string for a number; a fraction for an integer; a die of 7; a match length of 0; a
  `seq` of 0; a version 4 or upper-case command id; a match id with a space; an
  unknown side; a pair of dice with one die; a deadline without a time zone. Variants
  that stay valid parse: a deadline with an offset, `cmd_id: null` in an error; an
  unknown field is dropped (E008 to E011).
- **I008-DRIFT-CHECK**: `make gen-types` twice leaves no difference; `make check-types`
  passes on the tree; in a scratch copy of the repository, a field added to a protocol
  model makes `make check-types` fail with the diff and the message, and the pytest
  drift test fail (S003, E004); a hand edit and an extra file in the generated folder
  of the scratch copy fail it too (E005, E006); a REST field with a default stops the
  export with `ContractError` (E002).
- **I009-TYPE-CHECK**: `make typecheck-frontend` builds the generated project and the
  app; a deliberate misuse of a generated type in app code fails it (shown once, in a
  scratch copy) (F010).
- **I010-FULL-VALIDATION**: `make check`, `make gen-types` twice without a difference,
  `make check-types`, `make docs`, `uv run lint-imports`, and `uv run pre-commit run
  --files <every changed file>` pass (S007).

**Test Data Requirements**

- **T001-GOLDEN-FIXTURES**: `contracts/fixtures/protocol-messages.json` (BG-19), read by
  Vitest through the loader; its ids are mapped to their brands.
- **T002-SMALL-DOCUMENTS**: hand-written REST documents and schema maps for U001 to
  U004.
- **T003-BROKEN-COPIES**: built in the test with `replaceAt` and `removeAt` from
  `src/test/json.ts`, from the fixtures `ack`, `submit-play`, `error-stale-turn`,
  `event-dice-rolled`, `event-match-created`, `snapshot-after-a-taken-double`,
  `decision-play` (its `deadline`), `match-snapshot-new-match` and
  `create-match-against-random`.

## Risk Assessment

- **R001-GENERATOR-UPGRADES**: a new Hey API version changes the generated code. Impact
  medium, probability certain over time. Mitigation: the exact pin; a Dependabot pull
  request for it fails the contract job until someone runs `make gen-types` on its
  branch and reviews the diff (documented in the daily workflow).
- **R002-EXACT-OPTIONAL-PROPERTY-TYPES**: the bundled client does not compile with
  `exactOptionalPropertyTypes` (12 errors in `client/` and `core/`). Impact high (no
  type check), probability certain. Mitigation: its own TypeScript project without that
  option; the app reads its declarations with it (Q007).
- **R003-TOLERANT-ZOD-OBJECTS**: the generated object schemas drop unknown fields where
  the protocol's models refuse them. Impact low: the frontend and the server ship
  together, and a dropped field is one the client never reads. Mitigation: the fixture
  test checks that parsing drops nothing; documented (Q011).
- **R004-THE-APP-BEHIND-THE-EXPORT**: the export builds the whole app with
  `create_app`. BG-22 adds a process pool whose workers start on first use; M3 adds a
  database. Impact medium, probability low. Mitigation: the export never serves; the
  in-process test checks that no child process is left and the fresh-process test that
  nothing reaches stderr with warnings as errors; a database connection opened at
  build time would fail the export, and M3 then gives it a document-only path (Q004).
- **R005-PARALLEL-SHARED-FILES**: BG-18 and BG-22 edit the same files. Impact medium,
  probability high. Mitigation: no edit to `main.py`, `api/` or `backend/ai/`; every
  shared edit is additive and placed away from their hunks (listed in the plan).
- **R006-FRAMEWORK-UPGRADES**: a FastAPI or Pydantic upgrade can change the document
  (BG-23 R007). Impact medium, probability medium. Mitigation: `uv.lock` is in the
  contract filter, and the pytest drift test runs in the backend job.
- **R007-TRANSITIVE-ADVISORIES**: Hey API 0.99.0 pins `cross-spawn` 7.0.6, `semver`
  7.8.4 and `js-yaml` 4.2.0, which have advisories (three critical, two high, one
  moderate). Impact low (a build tool, local input, the Windows-only command
  injection), probability certain. Mitigation: npm `overrides` scoped to Hey API's
  packages reuse the patched releases already in the tree; remove them when Hey API
  updates its pins (Q006).
- **R008-PLATFORM-DIFFERENCES**: generated files that differ between macOS and Linux
  would make CI fail. Impact medium, probability low. Mitigation: the output does not
  depend on its folder (generated twice into different folders, identical), on a
  tsconfig, or on the platform's line ends; the CI job is the proof on Linux.

## Open Questions

All are decided; the decisions are recorded here so BG-24 and BG-26 can rely on them.

### Q001-EXPORT-MODULE-AND-COMMAND
**Question:** Where does `export-contracts` live, how is it invoked, and how does it sit
in the server's layers?

**Decision:** `backgammon_server/contracts.py`, a module beside the composition root,
with the console script `export-contracts = "backgammon_server.contracts:main"`.
`export-contracts [PATH]` writes to `PATH`, by default `contracts/openapi.json` relative
to the working directory; a missing folder is refused (exit 2) rather than created. The
layers contract becomes `contracts`, `main`, `api | infrastructure`, `application`.

**Rationale:** the export needs the app exactly as the composition root builds it, and
only `main` may import `api`; a module on top of `main` reuses `create_app` without
touching `main.py`, which BG-22 rewrites. A console script is the package's own
command, runnable from any shell with `uv run`. Refusing a missing folder catches a run
from the wrong directory instead of writing a stray `contracts/` there.

**Impact:** `make gen-types` runs `uv run export-contracts contracts/openapi.json`; the
import-linter output lists one more layer.

### Q002-DOCUMENT-CONTENTS
**Question:** What goes into `contracts/openapi.json`, and does the served document
change?

**Decision:** the served REST document, unchanged, plus every schema
`json_schemas(ref_template="#/components/schemas/{model}")` returns: 71 definitions, the
26 of the routes and 45 more, among them `ClientMessage`, `ServerMessage` and
`MatchEvent`. A conflicting definition fails the export. Nothing else is added: no
`servers` (the client uses relative URLs, behind the Vite proxy and in production), no
vendor extension for the socket. `/api/v1/openapi.json` stays as BG-23 made it.

**Rationale:** ADR-006 asks for one document with the unions as named schemas; adding
the whole protocol rather than a list of unions means BG-24's new messages flow in
without touching the export. The served document describes the HTTP routes, and BG-23's
tests pin it; changing it would edit `api/app.py`, which BG-22 changes. OpenAPI has no
channels: which socket carries which union stays in the docs (ADR-006, Negative).

**Impact:** BG-24 adds a new top-level wire type to `backgammon_protocol.schema._ROOTS`
(a new message of an existing union needs nothing), then runs `make gen-types`. A REST
body keeps the protocol's rule of no defaults: FastAPI leaves `"default": null` out of
its copy, so a field with a default makes the two definitions differ and stops the
export (E002, shown in the plan's log).

### Q003-CANONICAL-TEXT
**Question:** How is the document written so that two runs give the same bytes?

**Decision:** `json.dumps(indent=2, sort_keys=True, ensure_ascii=False)` plus one
newline, written as UTF-8 with LF line ends. The app is built with an empty environment,
so `BG_` variables play no part.

**Rationale:** sorted keys remove every dependence on dict order; the document holds no
time, id or path. Unescaped UTF-8 keeps a future accented description readable in a
diff. The same style as the protocol's own export and fixtures.

**Impact:** a protocol change shows up in review as a small, sorted diff.

### Q004-BUILDING-WITHOUT-SERVING
**Question:** `create_app()` builds a whole application (with BG-22, a process pool):
how does the export avoid leaving a process or a warning behind?

**Decision:** the export calls `create_app(environ={}).openapi()` and never serves, nor
enters the app's lifespan. BG-22's pool starts its workers on first use, so none
starts. Two tests guard it: in process, `multiprocessing.active_children()` is empty
after the command; in fresh processes, the installed command exits 0 with nothing on
stderr under `PYTHONWARNINGS=error`.

**Rationale:** the document depends on the routes only, and `create_app` is the one
place that knows how the served app is built, so the contract cannot drift from it.
Running the lifespan would also run future start-up work (a sweeper, a database
connection) for nothing.

**Impact:** if `create_app` ever opens a connection or starts a process at build time,
these tests fail, and the export then needs a document-only path (R004).

### Q005-GENERATOR-AND-PLUGINS
**Question:** Which generator version and plugins, with which options?

**Decision:** `@hey-api/openapi-ts` 0.99.0 (2026-06-22, the latest release), exact, with
`frontend/openapi-ts.config.ts`:
- `input: "../contracts/openapi.json"`; `output.path: "src/shared/api/generated"`;
  `output.tsConfigPath: null`; `output.header` adds a line pointing to `make gen-types`;
- `@hey-api/client-fetch`: the fetch client, bundled in the output (the
  `@hey-api/client-fetch` package is deprecated since 0.73);
- `@hey-api/typescript`: types, closed sets as unions of literals (no enums, TY109);
- `@hey-api/sdk` with `validator: { response: "zod" }`: flat, tree-shakeable functions
  that parse every response body with its Zod schema;
- `zod` with `dates: { offset: true }`: `deadline` accepts an offset, as RFC 3339
  `date-time` and Pydantic's `AwareDatetime` do (by default Zod accepts only `Z`);
- `@tanstack/react-query`: query options and keys for the reads, mutation options for
  the writes.

`npm run gen:api` runs `openapi-ts --no-log-file`. For the drift check, `make` sets
`GEN_API_INPUT` and `GEN_API_OUTPUT`, which the configuration reads: the generator's
`--input` and `--output` flags would replace the whole `output` object and drop the
header (seen in the spike).

**Rationale:** ADR-006 names Hey API; one configuration gives the three outputs. Response
validation in the SDK means no REST call can skip TY405. Without a tsconfig lookup, the
output depends on the configuration and the contract only (checked: identical with the
app's tsconfig). Request validation is off: the server validates requests, and ADR-006
asks the client to validate what arrives.

**Impact:** BG-26 calls the SDK or the Query options; an invalid response surfaces as the
call's error (or a thrown error with `throwOnError`). The secured operations carry the
`SessionCookie` scheme, but the client sends nothing for it: the browser sends the
HttpOnly cookie itself on same-origin requests, so BG-26 configures no `auth`.

### Q006-PACKAGES-AND-ADVISORIES
**Question:** Which releases are installed, and what about the advisories of Hey API's
pinned dependencies?

**Decision:** installed with `--save-exact --min-release-age=14`:

| Package | Version | Released | Why |
|---|---|---|---|
| `@hey-api/openapi-ts` | 0.99.0 | 2026-06-22 | dev: the generator |
| `@tanstack/react-query` | 5.108.7 | 2026-12-08 | runtime: the generated Query options import it (5.108.8, 2026-12-17, is too young) |
| `@tanstack/query-core` | 5.108.7 | 2026-12-08 | TanStack Query's core, pinned by it |

The lockfile gains 42 packages, all dependencies of these, the youngest released on
2026-12-08; two existing entries (`@types/react`, `csstype`) only change from `dev` to
`devOptional`, because TanStack Query names `@types/react` as an optional peer.
`package.json` gains npm `overrides` scoped to Hey API's packages: `cross-spawn` 7.1.2
and `semver` 7.8.6 for `@hey-api/shared`, `js-yaml` 4.3.3 for
`@hey-api/json-schema-ref-parser`, the patched releases the tree already holds.

**Rationale:** the project's 14-day rule. Hey API pins `cross-spawn` 7.0.6, `semver`
7.8.4 and `js-yaml` 4.2.0, which `npm audit` reports (cross-spawn's command injection on
Windows, js-yaml's quadratic merge keys, semver's ReDoS); the overrides are semver-
compatible, add no new version to the tree, and keep `npm audit` at zero, as it was. The
generated output is the same with and without them.

**Impact:** drop the overrides when Hey API updates its pins (R007).

### Q007-TYPE-CHECKING-THE-GENERATED-CODE
**Question:** The bundled client fails `exactOptionalPropertyTypes` (12 errors). How is
the generated code still type-checked by `tsc`?

**Decision:** a TypeScript project of its own, `tsconfig.generated.json`: `composite`,
declarations only (into `node_modules/.tmp/generated-api`), every option of the app
except `exactOptionalPropertyTypes`, which is off. `tsconfig.app.json` excludes the
folder and references the project; `tsconfig.json` lists it. `tsc -b` builds it first,
then checks the app against its declarations with the full options.

**Rationale:** the generated code must not be edited, and the app must not lose a
strictness flag for it. Alternatives rejected: turning the flag off for the whole app;
`@ts-nocheck` (no type check at all); the deprecated client package (deprecated, and a
runtime dependency); post-processing the output (an edit by another name).

**Impact:** `npm run typecheck` and `npm run build` keep working unchanged (`tsc -b`);
Vite and Vitest transpile without looking at projects. The app sees the generated
types as declarations, so a misuse fails `tsc` as before.

### Q008-BRANDED-MAPPING-SCOPE
**Question:** How much of TY107's mapping (generated DTOs to branded domain types)
belongs here?

**Decision:** what the fixture test and a small typed wrapper need: `parseWire` (Q012)
and the five branded ids with their guards and mappers, built on the generated schemas
and living in `src/shared/api/`, never inside the generated folder. No domain message
type: BG-26 writes those, with these brands, for the messages it consumes.

**Rationale:** the brands are the part every later mapping shares, and their formats must
come from the contract, not from regular expressions copied into TypeScript; the
message types belong with their first consumer (Z113).

**Impact:** BG-26 maps, for example, an `ack` to `{ cmdId: toCommandId(message.cmd_id),
… }` after `parseWire(zServerMessage, frame)`.

### Q009-DRIFT-CHECKS
**Question:** How do `make gen-types` and `make check-types` work, and what else catches
drift?

**Decision:** `gen-types` exports into `contracts/openapi.json` and generates into the
folder. `check-types` regenerates both into a temporary folder, compares them with the
working tree with `diff -ru` (changed, missing and extra files alike), prints the diff
and fails with "…: run `make gen-types` and commit the result", or prints that both are
up to date. `make check` runs it. A pytest test also compares the committed
`contracts/openapi.json` with a fresh export.

**Rationale:** comparing a fresh copy with the working tree never writes there, gives
the same answer as "would regenerating change committed files" in CI's fresh checkout,
and does not fail locally on regenerated files that are not committed yet. The pytest
test fails `make test-backend` at the first run after a model change, as the fixture
drift tests do.

**Impact:** a pull request that changes a model, a route or the generator must commit
the regenerated files.

### Q010-CI-JOB
**Question:** What does the CI job run, and when?

**Decision:** a `contracts` job, "Contract drift (export, codegen)", gated by a
`contracts` filter: the shared files (`Makefile`, `ci.yml`), `backend/protocol/**`,
`backend/server/**`, `contracts/**`, `frontend/openapi-ts.config.ts`,
`frontend/src/shared/api/generated/**`, `frontend/package.json`,
`frontend/package-lock.json` and `uv.lock`. It installs the workspace (`uv sync
--locked`) and the frontend (`npm ci`), then runs `make check-types`. `ci-ok` needs it;
the workflow's read-only permissions apply.

**Rationale:** the paths that can change the contract or the client, and the generated
files themselves (a hand edit must run the check). `uv.lock` covers a FastAPI or
Pydantic upgrade (R006). The steps mirror the backend and frontend jobs, and the job
calls the same `make` target as a developer.

**Impact:** the edit is additive: one output, one filter, one job, one name in `ci-ok`.
BG-18 adds `contracts/**` to the backend and frontend filters, which fits.

### Q011-TOLERANT-ZOD-OBJECTS
**Question:** The protocol's models are closed (`additionalProperties: false`), but the
generated Zod schemas use `z.object`, which drops unknown keys. Is that acceptable?

**Decision:** yes, as generated. Every other check holds: required keys, `null` only
where allowed, types without coercion, formats, ranges, closed sets and discriminators.
The fixture test checks that parsing drops nothing from any fixture, so the generated
schemas know every field the server sends.

**Rationale:** the generator offers no strict objects, and the output is never edited.
The frontend and the server ship together, so the compatibility rules of the protocol
(a new server field is breaking for Python readers, and bumps the version) are
unchanged; a browser that tolerates an unknown field is only safer during a deployment.

**Impact:** documented in the Wire protocol chapter; I007 pins it.

### Q012-WIRE-PARSER
**Question:** What does the small typed wrapper look like?

**Decision:** `parseWire(schema, value)` takes a generated schema and any value, and
returns `{ ok: true, value }`, typed as the schema's output, or `{ ok: false, issues }`,
each issue the field's path and Zod's message; `formatWireIssue` writes `<path>:
<message>`. It takes the schema rather than a name so that the result is typed without
a cast.

**Rationale:** BG-26's `WsClient` must report an invalid frame, never cast it (TY405,
TZ103); a result type keeps that explicit (TY403) and matches `parseTheme` and
`parseBoardFixtures`. A deeply read-only output type was tried and dropped: a generic
`T` is not assignable to a conditional mapped type without a cast, and BG-26's domain
types, which are read-only, are where TY300 applies.

**Impact:** BG-26 calls `parseWire(zServerMessage, JSON.parse(text))`.

### Q013-FIXTURE-TEST
**Question:** How does Vitest validate the golden protocol fixtures?

**Decision:** `src/fixtures/protocol-fixtures.ts` loads and checks the file's format;
`src/shared/api/protocol-fixtures.test.ts` maps each schema name to its generated
schema, parses every fixture (I005), checks that the unions' every `type` appears
(I006), and refuses broken copies built with `replaceAt` and `removeAt` (I007).

**Rationale:** the loader follows `golden-fixtures.ts` (the only code that knows where the
file lives; production code cannot import it). Comparing the parsed value with the
fixture catches a client older than the fixtures.

**Impact:** the frontend's tests depend on `contracts/fixtures/`, which BG-18 adds to the
frontend filter.

### Q014-BOARD-FIXTURES
**Question:** BG-14 left open (its D005, Q009) whether the board fixture files join the
generated contract.

**Decision:** no. `golden-positions.json` and `play-graphs.json` stay in the board
fixture format, read by the hand-written `parseBoardFixtures`.

**Rationale:** they are test data, not wire messages, and `backgammon_protocol` does not
define them; the domain parser checks invariants a JSON Schema cannot (checker counts,
one side per point). The graphs inside `play-graphs.json` are protocol graphs: BG-27 can
parse them with `zPlayGraphView`.

**Impact:** none on BG-14's code.

### Q015-DOCS
**Question:** Where is the regeneration documented?

**Decision:** the daily-workflow page (the two targets in the table, the "arrive later"
row removed, a section on the contract and the generated client), `frontend/README.md`
(stack, scripts, an "API client" section, coverage), the `AGENTS.md` quick reference and
project structure, a section in the Wire protocol overview, the REST page's OpenAPI
section, `contracts/README.md`, `.claude/rules/contracts.md` and the server's README.

**Rationale:** the DoD lists the first three; the others still said "from M2" or "will".

**Impact:** `make docs` builds the mirrored pages with warnings as errors.
