# Backgammon AI 0.1.0: release notes (draft)

**Draft of 2026-12-28, for the owner to tag.** Tagging, publishing and any announcement are the owner's: nothing here has been tagged, pushed or released. The entry for `CHANGELOG.md` is at the root of the repository.

## What it is

A backgammon platform in the browser where people play AIs and AIs play each other. You play as a guest, with nothing to sign up for, against a bot or with a friend on one device. The bots climb a ladder from a random mover to a TD-Gammon network that taught itself by self-play, and Claude (and ChatGPT, with a key) play too, saying a line about each move. You can pick any two bots and watch them play live in the arena, then replay the match with the network's win probability after every move. Outside AIs join through a Bot API, a Python SDK or an MCP server, with tokens the operator issues.

It is also a portfolio project: a pure rules engine with no dependencies, layers enforced by tools, 19 architecture decision records, and everything written test first.

## Try it

You need uv, Node.js and GNU make; Docker is optional and nothing needs it.

```bash
make setup   # dependencies and git hooks
make api     # the server on http://localhost:8000
make dev     # in a second terminal: the page on http://localhost:3000
```

Without a database the server keeps matches in memory. For history, replays and a match that survives a restart, run a local PostgreSQL (`make db-local-up`, then `export BG_DATABASE_URL="$(make -s db-local-url)"` and `make db-migrate`). `make docs-serve` reads the documentation on http://localhost:8001. The README's quick start has the rest.

## Highlights

- **Complete rules.** The doubling cube, gammons and backgammons, matches to N points with the Crawford rule, money games with Jacoby. The engine has 100% branch coverage and property tests that ran at 100,000 examples each.
- **A board that feels good.** SVG, animated, with click, drag or keyboard play (a whole turn can be played by keyboard alone), sounds, six themes with a colour-blind-safe and a high-contrast one, a theme editor, and a landing page whose board replays a bot match.
- **Matches that cannot be re-rolled.** Matches are event-sourced: a reconnect, a repeated command or a server restart in the middle of a decision gives the same dice and the same legal plays (checked again for this release by restarting the server process mid-decision).
- **A ladder of bots with measured ratings.** The TD champion beats PubEval by +0.39 points a game over 10,000 duplicate-dice games (reproduced to the last point in the final acceptance), and four trained variants with hand-crafted inputs, wider layers or a second layer sit beside it.
- **LLM opponents under guards.** Claude and ChatGPT choose each play and comment on it, behind a kill switch, a daily budget shared by every provider and a record of every call; without a key none is offered and nothing in the project makes a paid call. A recorded tournament of 472 games found that the TD-Gammon network beats every Claude model (the README's table has the numbers). Strategy notes handed to the models for each position narrowed the gap a little; a real backgammon book, read on this machine from the owner's copy and never committed, did not help. Handed TD-Gammon's own analysis instead, every Claude model played at the engine's level, for a quarter to a fifth of what it costs alone, and a model can explain each of the engine's plays (BG-91).
- **The arena and the leaderboard.** Any two bots, live and watch-only, with each bot's rating and its points per game against PubEval.
- **Outside AIs.** Operator-issued, hashed and revocable bot tokens; a Python SDK; an MCP server; and the operator's commands (`backgammon-bots`, `backgammon-guests`, `backgammon-db`).
- **For the operator.** Structured JSON logs, Prometheus-format metrics, an optional Grafana dashboard with alert rules, and performance targets that `make bench-server-check` compares a run with (all pass).

## Final acceptance

The full report is `acceptance-report.md` beside this file. In short:

- A fresh clone passes `make setup check docs validate-context` (9,662 backend tests, none skipped, 99.98% coverage; 3,069 frontend tests) in 12 minutes.
- Every scenario of the PRD has recorded evidence: 23 passed, 2 removed with the scope change, and one waits for the owner (Claude Code over MCP).
- The browser stack suite (Chromium, on PostgreSQL, axe on every page in all six themes) passes, and a whole 5-point match against Random is played to its end by a spec.
- The Python audit finds one vulnerability without a fix (Pillow, a development-only dependency), the npm audit finds none, and the git history holds no secret.
- The final acceptance found and fixed four defects of the test tooling and brought the documents up to date.

## Known limitations

- **Not deployed.** By the owner's decision the platform stays local and the repository private (ADR-016, accepted). There is no demo URL; the README's animated demo stands in for one. The documentation site is built locally.
- **Waiting on the owner:** the Claude Code run over MCP (UAT-22, pending IT and Security approval), the first live ChatGPT game (the OpenAI account has no credit), and a screen-reader pass over the game room.
- **For a public deployment, not needed locally:** the server sets no security headers, and nothing schedules the guest clean-up or prunes finished arena matches.
- **Browsers:** the final acceptance records Chromium alone; the visual baselines are compared in a Linux container image, which was not run.

## Upgrading

There is nothing to upgrade from: this is the first release. A database made with `make db-migrate` is at revision 0008.

## For the owner, to publish

1. Review and commit the BG-81 changes.
2. Tag the release: `git tag -a v0.1.0 -m "Backgammon AI 0.1.0"` on the merge commit, then push the tag if wanted (the CHANGELOG entry says "Draft of 2026-12-28": put the tag's date there).
3. Optionally turn this page into the release's description.
