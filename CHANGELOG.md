# Changelog

All notable changes to this project are recorded here, in the format of
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The project follows
[Semantic Versioning](https://semver.org/) from its first release.

## [0.1.0] - Draft of 2026-12-28, for the owner to tag

The first release: a complete backgammon platform that runs on one machine, with no Docker
and no account to create. It closes the plan of milestones M0 to M6 (final acceptance:
BG-81, `.knowledge/artifacts/tickets/BG-81/acceptance-report.md`). Nothing is deployed
(ADR-016, accepted as the local-only decision).

### Added

- **The game.**
  - A pure rules engine with no dependencies: the doubling cube, gammons and backgammons,
    matches to N points with the Crawford rule, money games with the Jacoby rule, a legal-move
    graph for each roll, and GNU Backgammon's position and match ids. It holds 100% branch
    coverage, property tests (2,000 examples in a check, 100,000 in the nightly profile) and
    about 60 hand-verified positions.
  - A React board: SVG with an HTML overlay of native buttons, click, drag or keyboard play,
    animated moves, sounds, and six themes (a colour-blind-safe and a high-contrast one among
    them) with a theme editor, a contrast check and a shareable theme file or link.
- **The platform.**
  - A FastAPI server with a REST API and a WebSocket per match. The server decides what is
    legal; matches are event-sourced, so a reconnect, a repeated command, a restart or a
    replay never re-rolls the dice.
  - Everyone is a guest, with nothing to sign up for: a browser cookie keeps the history and
    the replays of a guest's own matches, in PostgreSQL (or in memory for development).
  - Hot-seat play on one device, and a landing page whose board replays a recorded bot match.
- **Bots.**
  - A ladder from Random through PubEval, a hand-written heuristic and n-ply search to a
    TD-Gammon network that taught itself by TD(lambda) self-play, each with a measured FIBS
    rating and its points per game against PubEval. The champion beats PubEval by +0.39
    points a game over 10,000 duplicate-dice games, and four trained variants with
    hand-crafted inputs, wider layers or a second layer are promoted beside it (ADR-013,
    ADR-019).
  - Claude (Haiku, Sonnet and Opus) and, with an OpenAI key, ChatGPT (GPT-6 Luna and GPT-6.3
    Astra) as opponents that say a line about each play, behind an operator's kill switch, a
    daily budget in dollars shared by every provider, a record of every call and a fallback to
    the heuristic bot (ADR-014). Without a key none is offered and no paid call is made.
  - Commentary in the game room, the arena and the replay, and a win-probability chart in
    the replay.
- **The AI arena.** Any two bots, Claude against the TD network included, play a live match
  that anyone can watch (and cannot affect) and replay, with a bot leaderboard (ADR-017). An
  arena command line plays and rates bots, records LLM games and runs the strategy-notes
  experiment, with the project's own notes or with a corpus made on this machine from the
  owner's own books (`make book-corpus`; the books and their text are never committed), or
  with an engine's work instead: its advice, solved examples, or its play to explain
  (`--strategy advice|examples|explain`).
- **Outside AIs.** A Bot API with operator-issued, hashed and revocable tokens; a Python bot
  SDK; an MCP server so that an LLM client such as Claude Code can play; and the operator's
  command line (`backgammon-bots`, `backgammon-guests`, `backgammon-db`).
- **Reports.** A recorded tournament of 472 games between Claude models, PubEval and the TD
  network (the network beats every Claude model); what strategy notes and a real book do
  for the Claude models (a little for the notes, nothing shown for the book); the TD
  variants' results; shareable vertical clips of recorded games; and the models with the
  engine (BG-91): handed TD-Gammon's analysis, every Claude model plays at its level for a
  quarter to a fifth of its cost alone, solved examples do not help, and a model can explain
  the engine's plays, after a 90,000-game tournament of the trained networks; and the ladder
  (BG-92): games won out of 10 against PubEval and the networks (Claude alone 1.4 to 2.8,
  with TD-Gammon as a tool 4.5 to 7.0), every move graded by GNU Backgammon, and the best
  network against GNU Backgammon (4.4 games in 10 at its world-class setting);
  and longer training (BG-93): TD Expert Deep trained on to a million games beats its
  300,000-game self (+0.039 points a game) and joins the models as `td-expert-deep-1m`.
- **Public.** The repository is public since 2026-12-29 (BG-94). Its history starts at the
  workspace's set-up; the agent tooling it was built with (workflow skills, coding-standards
  packs) is not published, and `make validate-context` skips without it.
- **Operations.** Structured JSON logs with request, match and command correlation, and
  Prometheus-format metrics with an optional Grafana dashboard and alert rules (ADR-018); a
  server benchmark with recorded performance targets; Lighthouse, size and accessibility
  budgets, with axe on every page in all six themes.
- **Development.** Everything runs natively: `make setup`, `make api`, `make dev`,
  `make db-local-up` for PostgreSQL, `make e2e-native` for the browser stack suite (Docker
  stays optional, for whoever has it). Strict typing and `mypy --strict`, import-linter,
  deptry, coverage gates, a generated and drift-checked contract, and a documentation site
  (Sphinx over the knowledge base) with 19 architecture decision records, built locally.

### Security

- Guest sessions are stored as SHA-256 hashes; the session cookie is `HttpOnly`,
  `SameSite=Lax` and `Secure` in production; an Origin allowlist guards the sockets and the
  unsafe cookie requests; guest creation is rate-limited; bot tokens are hashed.
- No secret reaches a log (a redactor and a canary test); the metrics endpoint is off in
  production unless a token is set.
- The final audit found no vulnerable npm package, one Python finding without a fix (Pillow
  13.0.0, CVE-2026-137940, a development-only dependency that composes the README's images),
  and no secret in the git history. See `SECURITY.md`.

### Known limitations

- Not deployed, and no demo URL: the owner chose to keep the platform local and the
  repository private (ADR-016). The documentation site is built locally, not published
  (ADR-015).
- Waiting on the owner: the Claude Code run over MCP (UAT-22, pending IT and Security
  approval), the first live ChatGPT game (the OpenAI account has no credit), and a
  screen-reader pass of the game room.
- The server sets no security headers (HSTS, a content security policy) and nothing schedules
  the guest clean-up or prunes finished arena matches: both belong to a public deployment,
  which this release does not make.
- Visual baselines are compared only in a Linux container image; the final acceptance, with
  no Docker, did not re-compare them. Its record is Chromium's alone: WebKit and Firefox play
  the game's sounds aloud on the owner's machine (earlier tickets ran all four profiles in
  the Linux image).
