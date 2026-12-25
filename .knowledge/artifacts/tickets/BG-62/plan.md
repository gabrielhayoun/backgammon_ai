# Implementation Plan: MCP game finding and the Claude Code acceptance run

**File:** `.knowledge/artifacts/tickets/BG-62/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-62/spec.md`
**Task ID:** BG-62
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed except the owner's step (the commit point waits for review; UAT-22
is pending the owner's Claude Code run, not passed)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 10 / 10 (P010's Claude Code run is the owner's, and recorded as pending)

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-62-mcp-game-finding` from `origin/ft/BG-61-mcp-server` (BG-61 is in
  review; the branch is rebased onto `main` when it merges); `uv sync` done, and
  `npm --prefix frontend ci` for `make check`.
- Docker, for the acceptance test (a local run skips it without Docker, saying why; CI
  fails it). The manual run uses port 8091 for the API and its own PostgreSQL container
  on port 55491, and stops everything it starts.
- No commit, push or pull request; no change under `.github/`; no `claude mcp add`, and no
  reading or editing of any MCP client's configuration (Q009).

**Open questions (from spec Q###)**
- None blocking. Q001 (the arguments and the 1-point default), Q003 (the one change under
  `backend/`, and `CommandRefusedError.message`), Q004 (no challenge tools) and Q009 (the
  Claude Code run left to the owner) are worth review.

**Risks (from spec R###)**
- **R001-DOCKER-IN-CI**: P008 uses the server's skip-or-fail rule.
- **R002-SLOW-START**, **R003-LEAKED-PROCESSES**: P008 starts the server in a `finally`
  that terminates, then kills.

## 1. Implementation Strategy

- Test-first (Y415), inside out, each step keeping `uv run pytest sdk` green and the two
  SDK packages at 100% line and branch coverage.
- The small changes outside the package come first (P001, P002), because the tool relies on
  the server's names and the SDK's `message`.

## 2. Requirements Traceability

- **F001**, **F002**: P003. **F003**: P004. **F004**, **F005**: P005. **F006**: P002.
  **F007**: P001. **F008**: P001. **F009**: P006 to P008. **F010**: P009.
- **S001**, **S002**: P003 to P005. **S003**, **S004**: P009. **S005**: P002.
  **S006**, **S007**: P008. **S008**: P009. **S009**: P010.

## 3. Implementation Steps (P###)

- [x] **P001**: `CommandRefusedError.message` and its test (U001); the server's refusal of
  an opponent that is not built in names the built-in bots, with its test (U002).
- [x] **P002**: `backgammon-bots snippets [--server-url URL]`: `snippets`, `_server_url`,
  the sub-command, the module's docstring; tests (U003).
- [x] **P003**: the port's `start_match`, the fake gateway and the fake platform's route and
  builders; `Player.start_match` with its refusals; tests (U004).
- [x] **P004**: `MatchStarted` and `started_text`; tests (U005).
- [x] **P005**: the tool `start_match`, `DEFAULT_OPPONENT` and the `instructions` in
  `server.py`; tests in an MCP session (U006), and the secrecy scan (U007).
- [x] **P006**: the model's helpers (`Model.start`, `Model.until_owed`) and the in-process
  whole-match tests with the tool: a match, a money session, the real server's refusal
  (I001).
- [x] **P007**: the workspace: `mypy_path` lists `backend/server/tests`; `conftest.py`
  stops the session's PostgreSQL container and gives `database_url`.
- [x] **P008**: `mcp_stack` (the server process, the operator's commands, the stdio
  parameters) and `test_acceptance.py`: a whole match, the cube, the operator's match, the
  mistakes (I002).
- [x] **P009**: the docs: the MCP page (the tool, "Finding a game", a sample session from a
  real run, the acceptance test, the owner's runbook), the package README, the bot-tokens
  page, the Bot API page, the SDK's pages, the architecture table, `AGENTS.md`, the
  indexes.
- [x] **P010**: `make check`, `make docs`, `pre-commit` on the changed files; the manual run
  on ports 8091 and 55491. The Claude Code run (MT001, UAT-22) is the owner's: **pending,
  not passed**.

## 4. Test Plan

As the spec's testing strategy: U001 to U007 and I001 to I003, written before the code each
covers; `backgammon_mcp` and `backgammon_bot` at 100% line and branch coverage; the
acceptance scenarios (I002) are the end-to-end test of the MCP lane.

## 5. Validation

- `make check` exits 0; `make docs`; `uv run pre-commit run --files <changed files>`.
- Manual: the real server on port 8091 over PostgreSQL on port 55491, `backgammon-bots`
  for the bot and its token, and `backgammon-mcp` over stdio driven by the MCP SDK's client:
  `start_match`, a play out of the listed ones (refused, nothing changes), a play that is
  listed, the match played to its end, `list_matches`, and `start_match` with an unknown
  opponent; the transcript in the MCP page is from it, with no token in it.
- **UAT-22 (Claude Code over MCP finishes a match): pending the owner's run, not passed.**
  The runbook is in the MCP page.

## 6. Rollback

- Revert the branch's changes; no migration, no contract and no deployment to undo. The
  server's message gains a sentence and the SDK's error an attribute, both additive.

## Implementation Log (Populate During /implement)

- **P001**: the message of `BotNotFoundError` for an opponent that is not built in now ends
  with `the built-in bots are: bot-random`, built from the set the use case was given,
  sorted; the regex of the existing test checks it. `CommandRefusedError.message` is set
  beside `code` and tested in the existing test of the error.
- **P002**: the text is built by `snippets(server_url)`, a pure function; it runs before
  the settings are read, so the command works with no `BG_DATABASE_URL` and ignores any
  `BG_BOT_TOKEN` in the environment (a test plants one, and a database URL that is not a
  URL, and finds neither in the output). The address is shell-quoted with `shlex.quote`,
  and the Python snippet carries it as a JSON string; `ftp://` and a bare host are usage
  errors (status 2). `YOUR_BOT_TOKEN` was chosen over `<token>` because a shell reads an
  unquoted `<` as a redirection.
- **P003**: `Player.start_match` builds the request with the protocol's models (a
  `ValidationError` becomes the refusal of E003), sends it, and reads the new match with
  the same `_read` as the other tools, which is what shows it to the model. A refusal of
  the platform is told with its words (`error.message`), and a refusal in the read names
  the match (E002). The fake gateway answers `start_match` from a list of scripted
  matches, and refuses an opponent it does not know with the server's own words; the fake
  platform's `POST /matches` answers 201, and now sends the refusal's words, not a fixed
  "refused".
- **P004**, **P005**: the tool's arguments are flat with defaults (Q001); the parameter
  named `format` shadows a builtin only inside the tool, which ruff accepts. The output
  schema is `MatchStarted`'s. The tool's description stays under the 400 characters the
  existing test keeps.
- **P006**: `Model.until_owed(kind)` generalises `until_a_play_is_owed`, which the stale
  test needs for a turn.
- **P007**: `server_postgres` is importable from the MCP tests because the root's
  `pythonpath` already lists `backend/server/tests`; mypy needed the same in its path. The
  session fixture that stops the container is repeated in `sdk/mcp/tests/conftest.py`,
  since a conftest applies to its own folder only; stopping twice is harmless.
- **P008**: the processes are the installed console scripts, found beside the test's
  interpreter. Findings: the stale case needs the model to owe a *turn* (the opponent is
  idle after the other client's roll), so the test plays the first decision, then waits for
  a turn; "unchanged" is the state as `get_match_state` describes it and the `seq` as the
  server reads it, both read while the opponent is idle. Each scenario takes about 13
  seconds, four in all.
- **P009**: the sample session in the MCP page is from the manual run of P010, with the ids
  shortened.
- **P010**: the manual run found nothing to change. Everything it started was stopped
  (`docker stop` of the container, the server by the script); no `claude mcp` command was
  run and no MCP client configuration was read or changed.
