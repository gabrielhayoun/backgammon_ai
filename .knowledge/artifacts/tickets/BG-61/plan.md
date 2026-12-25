# Implementation Plan: `backgammon_mcp`: the server, its read and act tools and the rules resource

**File:** `.knowledge/artifacts/tickets/BG-61/plan.md`
**Spec:** `.knowledge/artifacts/tickets/BG-61/spec.md`
**Task ID:** BG-61
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Completed (the commit point waits for review)

---

## Progress Summary

**Status:** Completed: every step done and validated; the commit point waits for review
**Last Updated:** 2026-12-25
**Completed Steps:** 12 / 12

---

## 0. Preconditions, Open Questions, and Risks

**Preconditions**
- The branch `ft/BG-61-mcp-server` from `origin/ft/BG-60-bot-match-reads` (BG-60 is in
  review; the branch is rebased onto `main` when it merges); `uv sync` done, and
  `npm --prefix frontend ci` for `make check`.
- No Docker needed: the real-platform tests run in the test process over the in-memory
  store (Q015). The manual run uses port 8090 and stops everything it starts.
- No commit, push or pull request; no change under `.github/` (the paths filter already
  lists `sdk/**`); no change under `backend/`; no registration in Claude Code or any MCP
  client (Q016).

**Open questions (from spec Q###)**
- None blocking. Q001 (the MCP SDK's second major version and the three held-back
  transitive releases), Q004 (the extra tool `ready_for_next_game`), Q005 (the Player keeps
  the last shown decision, not only its `turn_id`) and Q016 (no registration) are worth
  review.

**Risks (from spec R###)**
- **R001-MCP-SDK-CHANGES**: P003 pins the version; P009 and P011 test through the real SDK.
- **R003-WAIT-LIMITS**: P008 tests the slices and the lock.

## 1. Implementation Strategy

- Test-first (Y415), inside out, each step keeping `uv run pytest sdk` green and the two
  SDK packages at 100% line and branch coverage.
- The workspace integration (P002) comes first, so that the type check, the import
  contracts and the coverage gate apply to every later step.

## 2. Requirements Traceability

- **F001**: P001. **F002**: P004. **F003**: P004. **F004**, **F005**: P006. **F006**: P005.
  **F007**: P007. **F008**, **F009**: P008, P009. **F010**: P009. **F011**: P010.
- **S001**: P002. **S002**: P010. **S003**, **S004**: P008, P009. **S005**: P009.
  **S006**: P008. **S007**: P011. **S008**: P011. **S009**: P012. **S010**: P012.

## 3. Implementation Steps (P###)

- [x] **P001**: the SDK's two reads: `BotClient.list_matches` and `match_detail`, with their
  tests (U001), and the SDK's exports.
- [x] **P002**: the workspace: `sdk/mcp/pyproject.toml`, the MCP SDK pinned with
  `uv add --package backgammon-mcp 'mcp==2.3.0'`, the three younger transitive releases held
  back in the root's `constraint-dependencies`, the root `pyproject.toml` (ruff, mypy,
  pytest, coverage, four import contracts), the Makefile, `docs/conf.py`, `uv.lock`.
- [x] **P003**: the dependency audit: every new locked package at least 14 days old (Q001).
- [x] **P004**: `errors.py`, `settings.py`, `ports.py`; tests (U002).
- [x] **P005**: `notation.py`; tests, with a Hypothesis property (U002).
- [x] **P006**: `views.py` and `describe.py`; tests on fixture matches (U003).
- [x] **P007**: `render.py`; tests, with the opening position word for word (U003).
- [x] **P008**: `player.py` over `FakeGateway`: the reads, the wait, the acts, the
  refusals, the resends (U004).
- [x] **P009**: `rules.py` and `server.py`: the tools, annotations, output schemas and the
  resource; tests over an in-memory MCP client session (U005).
- [x] **P010**: `cli.py` and `__main__.py`; tests (U006).
- [x] **P011**: the whole-match tests: a scripted match over the fake platform and the
  secrecy scan (U007, I001); a real-platform match against the Random bot with its
  mistakes, a stale turn and a lost answer (I002 to I004); the stdio subprocess (I005).
- [x] **P012**: the docs (`sdk/mcp/README.md`, `.knowledge/03-ai/13-mcp-server.md`, the
  index, `architecture.md`, `AGENTS.md`, the root README, the repository tour, the Bot API
  and SDK pages); `make check`, `make docs`, `pre-commit`; the manual run.

## 4. Test Plan

As the spec's testing strategy: U001 to U007 and I001 to I006, written before the code each
covers; the package at 100% line and branch coverage.

## 5. Validation

- `make check` exits 0; `make docs`; `uv run pre-commit run --files <changed files>`.
- Manual: the stdio server against a local app on port 8090, played with the SDK's stdio
  client; the transcript has no token.

## 6. Rollback

- Revert the branch's changes; no migration, no contract and no deployment to undo.

## Implementation Log (Populate During /implement)

- **P001**: `list_matches(limit=20, cursor=None)` and `match_detail(match_id)` on
  `BotClient`, over the existing `_call`, whose query parameters now take text as well as
  numbers; builders for the BG-60 models in the SDK's test helpers; exports for
  `BotMatches`, `BotMatchDetail` and `BotMatchSummary`.
- **P002**: the root's `constraint-dependencies` gain `python-multipart<0.0.35`,
  `rpds-py<2026.9.2` and `sse-starlette<3.7.2`; the lock gains the member and 13 packages.
  The MCP tests import the SDK's `sdk_server`, so `pythonpath` and `mypy_path` list
  `sdk/python/tests`. The Docker build is unaffected: its context holds `backend/` only.
- **P003**: found by reading `upload-time` in `uv.lock` after `uv add`: three packages
  were younger than 14 days. `uv lock --exclude-newer 2026-12-11` in a scratch project told
  which release each one resolves to, and gave the bounds.
- **P004 to P007**: as the spec. Design findings: the views are written from the bot's seat
  once, so no tool translates sides (Q010); the texts end with the next tool to call; a
  refusal for an action not listed explains a missing double from the state (Crawford, the
  cube's owner, its limit).
- **P008**: the Player. Two findings. A poll that answers at once with another match's
  decisions would make the wait spin: it rests a second (E010). A poll wakes for no match
  ending, so a wait that polled for its whole time would see the end late: the polls are
  slices of 3 seconds (Q006, E011).
- **P009**: the MCP SDK's second major version: `MCPServer` in place of FastMCP,
  `Annotated[CallToolResult, View]` for a text plus structured output, `ToolError` for a
  refusal, `mcp.types` for the result types, snake_case names in `ToolAnnotations` for the type checker.
- **P010**: `run` takes the settings' environment, the standard error stream, the function
  that serves and the client's factory, so that its tests need no process.
- **P011**: against the real platform the opening decision is a play, not a roll (the
  opening roll decides who moves), so the model's helper waits for a play instead of
  rolling first. A command can cause several events (a game's start causes two), so "applied
  once" compares a command's events with one send, not with 1.
- **P012**: the docs (`sdk/mcp/README.md`, `.knowledge/03-ai/13-mcp-server.md`, the index,
  `architecture.md`, `AGENTS.md`, the root README, the repository tour, the Bot API and
  SDK pages); `make check` (7,212 Python tests, `backgammon_mcp` and `backgammon_bot` at
  100% line and branch coverage, the engine too; the frontend's tests; contract drift),
  `make docs` and `pre-commit` on the changed files. The manual run: the real app in
  memory on port 8090, a token from the operator's use cases, a 1-point match against
  `bot-random` started with the SDK's client, then `python -m backgammon_mcp` as a
  subprocess and the MCP SDK's stdio client playing the whole match with the tools alone:
  204 tool calls, three deliberate mistakes (an illegal id, garbled notation, a roll out
  of turn) refused as tool errors with nothing applied, the match over, no token in the
  transcript. Findings: a roll that allows no move passes the turn by itself, so the text
  after `roll_dice` now says to call `wait_for_turn` in that case; the final state of a
  finished match no longer says whose turn it is. The script of the run must guard its
  `main` with `if __name__ == "__main__"`: the app's process pool spawns workers that
  import it.
