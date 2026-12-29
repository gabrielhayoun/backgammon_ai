# EPIC-04-TD-GAMMON-MCP: M4 TD-Gammon and the MCP Server

**Decomposed (2026-12-25):** this epic was written after the scope change of 2026-12-24 (PRD,
"Scope Change"; ADR-010), so it holds no dropped tickets. M4 was "Online play" in the first
plan; it is now the milestone where the built-in AI learns, an LLM client plays through MCP,
and bots get ratings. Nothing in it needs an account, a lobby or a second person.

**Epic Details:**
Teach the built-in AI by self-play, let an LLM client take a seat, and rate the bots, in
two lanes that share only the Bot API and the arena. The built-in AI lane is a chain:
the network and its files, the learner, the gate that promotes a champion, the champion
on the ladder, a cube strategy that reads its probabilities, matches in the arena, and
ratings from round-robins. The external AI lane builds the MCP server on the Python SDK.

- **Built-in AI lane:** the 196-80-5 network, its Tesauro encoding and its model files in
  `backgammon_ai`, with the `TDEvaluator` that plugs into the search (BG-53); the
  `backgammon_training` package with TD(λ) self-play and a finite-difference gradient test
  (BG-54); gating and the committed champion (BG-55); the champion on the ladder at 0, 1
  and 2 plies (BG-56); `CubeStrategy` (BG-58); matches to n points in the arena (BG-57);
  FIBS ratings for bots (BG-59); then the variants, added beside the champion and never
  replacing it: hand-crafted inputs, wider and deeper networks and the names they ship
  under (BG-87), and their full training and comparison (BG-88).
- **External AI lane:** Bot API reads and matches the operator sets up (BG-60), the
  `backgammon_mcp` server with its tools and its rules resource (BG-61), and the tools that
  find a game plus the Claude Code acceptance run (BG-62).
- **Done when:**
  - the TD network beats PubEval with 95% confidence over 10,000 duplicate-dice games, and
    the gating report is recorded (BG-55);
  - the committed champion plays on the ladder at 0, 1 and 2 plies (BG-56);
  - a round-robin between the built-in bots updates each bot's FIBS rating and records the
    changes, and the same seed gives the same ratings (BG-59);
  - an MCP client finishes a full match against a built-in bot through `backgammon-mcp`,
    over stdio, with an operator-issued token (BG-62); Claude Code does the same once the
    owner has approved its registration (UAT-22).
- **First to start:** BG-53 needs only M3's evaluator contract (BG-47, BG-48) and can start
  at once; BG-57 needs only M2's arena and can run beside the whole chain. BG-60 waits for
  the Bot API (BG-50) and the MCP lane for the SDK (BG-51). The training campaign in BG-55
  is the long pole of the epic.
- **Owner's setup:**
  - BG-55's training campaign runs for hours on the owner's machine; if it does not reach
    PubEval, the owner decides whether to tune and continue or to ship without a
    champion (blueprint Risk 3: the n-ply heuristic bot ships either way);
  - registering `backgammon-mcp` in Claude Code needs the owner, and company policy
    requires IT/Security approval (BG-62);
  - nothing in M4 spends on the Anthropic API.

**Decisions made while decomposing** (each one is repeated in the ticket that carries it):
- **Ratings are computed offline, through the arena, and committed.** A round-robin plays
  seeded matches, so the same seed gives the same ratings (the done-when above asks for
  it); the result is a versioned JSON file, like the champion, which the M5 server reads. A
  live round-robin on the server would need a paced runner, a database table and
  unseeded dice, and could not repeat (BG-57, BG-59, ADR-011).
- **Only built-in bots are rated.** Rating an outside bot needs it to play ladder bots over
  the Bot API, live. That is possible later without changing the file format; it is left
  out because no milestone needs it. PRD US-23 is met for the bots that run in the arena.
- **MCP finds a game without a lobby in three ways:** `start_match` against a built-in bot,
  `list_matches` for the bot's own matches, and `wait_for_turn`. A match between two
  outside bots is set up by the operator with `backgammon-bots match` (BG-60) and appears in
  `list_matches`. The planned `list_challenges`, `create_challenge` and `accept_challenge`
  are not built: they would be a lobby for bots.
- **The network's inference lives in `backgammon_ai` and its learning in
  `backgammon_training`,** so the server image carries the first and never the second
  (ADR-002, PRD section 6.2). ADR-013 is written with BG-53.
- **`CubeStrategy` serves the TD bots only.** Heuristic and PubEval keep BG-32's baseline
  cube rule, and resignation answers stay as ADR-012 decides.
- **The replay's win-probability chart is M5's** (BG-64, BG-70). M4 only provides the
  network's `probabilities`, which the chart will read.

| Key | Title | Lane | Effort | Branch |
|---|---|---|---|---|
| BG-53 | TD network: Tesauro encoding, forward pass, model files and `TDEvaluator` | Built-in AI | Medium | `ft/BG-53-td-network-evaluator` |
| BG-54 | `backgammon_training`: TD(λ) self-play with a gradient test | Built-in AI | High | `ft/BG-54-td-training` |
| BG-55 | Gating and the first champion | Built-in AI | High | `ft/BG-55-gating-champion` |
| BG-56 | TD-Gammon on the ladder: 0-, 1- and 2-ply bots | Built-in AI | Medium | `ft/BG-56-td-bots-ladder` |
| BG-57 | Arena matches to n points with the cube, and round-robins | Built-in AI | Medium | `ft/BG-57-arena-matches` |
| BG-58 | CubeStrategy: Janowski for money games, match-equity take points for matches | Built-in AI | Medium | `ft/BG-58-cube-strategy` |
| BG-59 | FIBS ratings for bots from round-robins | Built-in AI | Medium | `ft/BG-59-fibs-ratings` |
| BG-60 | Bot API match reads and matches the operator sets up | External AI | Medium | `ft/BG-60-bot-match-reads` |
| BG-61 | `backgammon_mcp`: the server, its read and act tools and the rules resource | External AI | High | `ft/BG-61-mcp-server` |
| BG-62 | MCP game finding and the Claude Code acceptance run | External AI | Medium | `ft/BG-62-mcp-game-finding` |
| BG-87 | TD model variants: expert inputs, larger and deeper networks, named models | Built-in AI | High | `ft/BG-87-td-variants` |
| BG-88 | Train, compare and promote the TD variants | Built-in AI | High | `test/BG-88-td-variants-campaign` |
| BG-93 | Keep training the best networks to a million games, graded by GNU Backgammon | Built-in AI | Medium | `ft/BG-93-longer-training` |

- [ ] **BG-53: TD network: Tesauro encoding, forward pass, model files and `TDEvaluator`**

**Issue Type:** Task

**Summary:** TD network: Tesauro encoding, forward pass, model files and `TDEvaluator`

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-builtin, backend, ai, numpy

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-53-td-network-evaluator`

**Description:**
Give `backgammon_ai` everything it needs to use a TD-Gammon network, and nothing it needs
to train one (FR-302, DATA-10). A position becomes 196 inputs in Tesauro's encoding, always
from the side on roll; a 196-80-5 network turns them into five probabilities with a batched
numpy forward pass; its parameters travel as `weights.npz` plus `manifest.json`; and a
`TDEvaluator` implements BG-47's `Evaluator`, so the search can use it unchanged. ADR-013
records the choices that the learner (BG-54) and the server (M5) will both depend on.

**Acceptance Criteria:**
- [ ] ADR-013 (numpy TD training) is written and accepted. It records: numpy only, no deep
  learning framework; the 196-input encoding with its order; the five outputs and the
  equity formula; the file format and its versions; the learner's recipe as a starting point
  (TD(λ = 0.7), a learning rate decaying from 0.1 to 0.01, greedy self-play); and the
  finite-difference gradient test as the learner's proof of correctness (BG-54)
- [ ] An encoder turns a BG-47 `Position` into 196 floats: for each side, on roll first, 24
  points of 4 units each (units 1 to 3 are on when the point holds at least that many
  checkers; unit 4 holds the checkers above three, halved), then the bar (checkers halved)
  and the checkers borne off (over 15); a batch of positions gives one matrix. Hand-computed
  cases pin it: the starting position, a bar checker, a point of 7, a bear-off position
- [ ] A forward pass computes the hidden layer (80 sigmoid units) and the five outputs
  (the chances of a win, of a gammon or better, of a backgammon, and the two for a loss)
  for a batch, in float32 weights and float64 arithmetic or as the spec fixes; its result
  matches an independent pure-Python reference, written in the tests, to 1e-6 on random
  weights
- [ ] Equity follows from the outputs as the cubeless equity BG-47 defined (from -3 to +3,
  for the side on roll); outputs are clamped so that a win is at least a gammon and a
  gammon at least a backgammon, and the clamp is documented (the spec decides where it
  lives)
- [ ] `weights.npz` holds the four parameter arrays and `manifest.json` the format version,
  the shapes, the dtype, the encoding id, the SHA-256 of the weights file and the training
  provenance fields BG-54 fills (run id, games, seed, hyperparameters); loading refuses an
  unknown version, a wrong shape or a hash that does not match, each with its own error
- [ ] `TDEvaluator` implements `Evaluator`: it loads a model once, is picklable, keeps no
  state between calls (ADR-012), gives the same value to a position in any batch within the
  tolerance BG-48 Q004 allows, and also exposes the five probabilities for BG-58 and BG-64
- [ ] numpy becomes `backgammon-ai`'s first runtime dependency; `backgammon_engine` keeps
  none, and import-linter and deptry agree
- [ ] A small seeded model, written by a test helper, stands in for the champion in every
  test: nothing here depends on a trained network

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/td/` (a new subpackage: the encoder, the network, the model
  files, `TDEvaluator`; layout fixed in the spec)
- `backend/ai/pyproject.toml` (numpy), root `pyproject.toml` (import contracts), `uv.lock`
- `backend/ai/tests/`, `.knowledge/03-ai/` (a page on the network and its files)
- `.knowledge/artifacts/architecture/` (ADR-013; the planned list in `architecture.md`)

**Dependencies:**
- Blocks: BG-54, BG-56, BG-58, BG-64
- Is Blocked By: BG-47, BG-48
- Related To: BG-33 (PubEval's encoding is the other published input design), BG-20
  (pool workers hold the evaluator)

**Testing Requirements:**
- Unit Tests: the encoder on the hand-computed cases and on every unit boundary; the
  forward pass against the reference; the file round trip; each refusal of the loader; the
  clamp; pickling; batch invariance
- Integration Tests: `SearchPolicy(TDEvaluator(model), plies=1)` plays a game against the
  Random bot with the seeded model and always returns a legal play; the registry stays
  importable without numpy-heavy work at import time
- E2E Tests: none
- Manual Testing: print the encoding of the starting position and read it against Tesauro's
  description

**Related Sections from Blueprint:**
- Major Components > Component 7: Training; Component 5: Built-in AI
- Technical Decisions > Decision 13: numpy TD Training
- Risks and Mitigations > Risk 2 and Risk 3
- PRD: FR-302, FR-305, DATA-10

**Implementation Notes:**
- Perspective is the contract: the encoder always sees the side on roll, so one network
  plays both colours, and the learner flips values when the turn passes (BG-54).
- Keep the file format boring and versioned: a later network with more inputs gets a new
  encoding id and format version, never a silent change.
- Importing `backgammon_ai` must stay cheap for the arena's other bots: import numpy only
  where the network is used (PY614).
- New dependencies must have been released at least 14 days earlier.
- Standards: PY100, PY102, PY108, PY301, PY611, PY614, Y103, Y404, Y414, Z304, Z400.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-53/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-53-td-network-evaluator`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the network page in the AI chapter)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-54: `backgammon_training`: TD(λ) self-play with a gradient test**

**Issue Type:** Task

**Summary:** `backgammon_training`: TD(λ) self-play with a gradient test

**Effort Estimate:** High (for reference only)

**Labels:** m4, ai-builtin, backend, ai, training, numpy

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-54-td-training`

**Description:**
Add the offline learner (Component 7, US-33). The new `backgammon_training` package
plays the network against itself, greedily at 0 plies, and updates it with TD(λ = 0.7) and
eligibility traces, in numpy only. It is correct before it is fast: a finite-difference test
proves the gradients, and unit tests prove the perspective flip and the targets, which are
where training usually goes wrong (Risk 3). It writes models in BG-53's format and a
learning curve against PubEval.

**Acceptance Criteria:**
- [ ] `backend/training/` joins the uv workspace as `backgammon-training`, depends on
  `backgammon-ai`, the engine and numpy, and is never installed in the server image;
  import-linter forbids every other package to import it, and the Docker build still copies
  only the server's dependency closure
- [ ] The network's backward pass is written by hand and checked by a finite-difference
  test: central differences on float64 copies agree with the analytic gradient of every
  parameter, for random weights and random inputs, within a documented tolerance, as a
  parametrised test and a Hypothesis property
- [ ] The perspective flip is tested: after a move, the next position is valued for the
  other side, and the target for the mover's previous position is the flipped value (a win
  becomes a loss, a gammon win a gammon loss); terminal targets are the actual result as a
  five-vector (single, gammon or backgammon, for the winner and the loser)
- [ ] TD(λ) with eligibility traces updates the parameters after each move of a self-play
  game, with λ = 0.7 and a learning rate decaying from 0.1 to 0.01 over a planned number
  of games, all as settings; a hand-worked three-step example pins the update
- [ ] Self-play is greedy at 0 plies: each side takes the play whose resulting position
  its network values best, evaluated as one batch per decision; games run on the engine and
  BG-8's fast generator, with seeded dice and a seeded source, so one seed gives bit-for-bit
  the same weights in a single process
- [ ] The loop can spread games over processes (spawn, as ADR-012); how the workers and the
  learner share weights (frozen snapshots, with the learner replaying finished games, is the
  proposal) is fixed in the spec, and the single-process path stays the reference
- [ ] A command line (proposal: `backgammon-train`) starts or resumes a run: it takes a seed,
  the number of games and an output folder; saves a checkpoint (`weights.npz` and
  `manifest.json`) every N games; and, every K games, plays a short duplicate series
  against PubEval in the arena and appends the points per game to `curve.csv`
- [ ] A tiny run (a few games) is part of the test suite and shows that weights change and
  that the values of won games rise; a throughput figure (games per second, one process and
  many) is measured and recorded in the spec, since it sizes BG-55's campaign (Risk 2)
- [ ] Run folders are git-ignored; no weights are committed here

**Technical Details:**

**Packages and Paths:**
- `backend/training/` (`pyproject.toml`, `src/backgammon_training/`, `tests/`)
- Root `pyproject.toml` (workspace, pytest paths, import contracts, mypy), `.gitignore`
  (run folders), `Makefile` (typecheck and test cover the new member), `uv.lock`
- `.knowledge/03-ai/` (a page on training and how to run it)

**Dependencies:**
- Blocks: BG-55
- Is Blocked By: BG-31, BG-33, BG-53
- Related To: BG-9 (the move generator that sets self-play speed), BG-47 (the search
  stays out of training: self-play is 0-ply)

**Testing Requirements:**
- Unit Tests: the gradient test; the flip and the targets; the TD(λ) update on a worked
  example; the learning-rate schedule; checkpoints and resuming (a resumed run equals an
  uninterrupted one); the command line's arguments
- Integration Tests: a few seeded self-play games end to end; the same seed twice gives
  the same weights; the process-parallel path gives a legal, finished game for every worker
- E2E Tests: none
- Manual Testing: a 2,000-game run on the owner's machine, with its curve, recorded in the
  pull request

**Related Sections from Blueprint:**
- Major Components > Component 7: Training (never installed in the server image)
- Technical Decisions > Decision 13: numpy TD Training
- Risks and Mitigations > Risk 2: Pure-Python Speed; Risk 3: TD Training Does Not Converge
- PRD: FR-305, US-33, PRD section 6.2 (training code stays out of the server image)

**Implementation Notes:**
- Do not optimise before the gradient test and the flip are green (PY600, PY601): a fast
  learner of the wrong gradient wastes a campaign.
- The value of a position is for its side on roll, so the sign errors that sink most
  TD-Gammon reproductions sit in one place, the flip. Keep it in one small, tested function.
- If self-play is too slow to reach PubEval in a few hours, the options, in order, are
  processes, a faster position encoding, then BG-9's Rust option (PRD section 6.2); the
  benchmark decides, never a guess.
- New dependencies must have been released at least 14 days earlier.
- Standards: Y415, Y414, Y411, Y412, PY302, PY600, PY601, PY611, Z113, Z305.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-54/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-54-td-training`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the training page; `AGENTS.md` project
  structure lists `backend/training/`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-55: Gating and the first champion**

**Issue Type:** Task

**Summary:** Gating and the first champion

**Effort Estimate:** High (for reference only)

**Labels:** m4, ai-builtin, backend, ai, training, testing

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-55-gating-champion`

**Description:**
Make "only stronger networks ship" a rule the tools enforce (FR-305, US-33), then ship
the first one. A gating command plays a candidate against the incumbent over 10,000
duplicate-dice games and writes a report; a promotion command copies a candidate into
`models/champion/` only when that report passes and belongs to that candidate. The first
champion has no incumbent, so it is gated against PubEval. The ticket ends when a trained
champion, about 65 KB, is committed, with its gating report.

**Acceptance Criteria:**
- [ ] A gating command plays a candidate model against the champion (or against PubEval
  when no champion exists yet, or on request), both at 0 plies, over 10,000 games in
  duplicate-dice pairs, seeded; its report states the points per game for the candidate
  with the 95% interval over the 5,000 pairs, the win rate with its interval, the gammon
  and backgammon counts, the seed, the number of games, the code's commit and the time taken
- [ ] The gate passes only when the lower end of the points-per-game interval is above zero
  (BG-47's rule); the report records the verdict, and a failed gate exits with a non-zero
  status that says so
- [ ] A promotion command copies a candidate into the champion's folder only with a report
  that passed, names the same SHA-256 as the candidate's `weights.npz`, and is the newest
  for that candidate; it writes the report's summary into `manifest.json`, and refuses
  otherwise (a stale, failed or foreign report), each case with its own message
- [ ] The first champion is trained with BG-54's learner on the owner's machine, gated
  against PubEval, and committed: `weights.npz` (about 65 KB) and `manifest.json` under the
  model folder (proposed: `backend/ai/src/backgammon_ai/models/champion/`, which ships in the
  package), with the gating report beside them
- [ ] "TD beats PubEval with 95% confidence" (UAT-23): the committed report shows it over
  10,000 duplicate-dice games, and the arena reproduces it with the command in the pull
  request
- [ ] A test loads the committed champion, checks its hash against the manifest and that it
  beats the Random bot over 200 games; no test trains or gates a full run
- [ ] If the campaign has not beaten PubEval after the budget set in the spec (games and
  hours, from BG-54's throughput), the ticket stops there: the learning curve and the
  settings tried are recorded and the owner decides whether to tune and continue or to
  ship the ladder without a TD rung (Risk 3)

**Technical Details:**

**Packages and Paths:**
- `backend/training/src/backgammon_training/` (the gating and promotion commands)
- `backend/ai/src/backgammon_ai/models/champion/` (the committed model and its report;
  location fixed in the spec), `backend/ai/tests/`, `backend/training/tests/`
- `.knowledge/03-ai/` (the gate, the report and the champion's history)

**Dependencies:**
- Blocks: BG-56, BG-64
- Is Blocked By: BG-54
- Related To: BG-31 (the duplicate-dice runner and the interval), BG-18 (the nightly run
  does not gate: ten thousand games take too long for CI)

**Testing Requirements:**
- Unit Tests: the verdict from intervals just above, at and below zero; the promotion
  refusals; the report's round trip; the manifest update
- Integration Tests: a gate of a few games, end to end, with the seeded model from BG-53
  (the verdict is not asserted, the report's shape is); promotion of a model that passed a
  fake report
- E2E Tests: none
- Manual Testing: the training campaign, the gate against PubEval and the promotion, run
  on the owner's machine; their commands, seeds and timings recorded in the pull request

**Related Sections from Blueprint:**
- Major Components > Component 7: Training (gating; the champion is committed)
- Technical Decisions > Decision 13
- Risks and Mitigations > Risk 3
- Success Metrics > Technical Metrics (TD beats PubEval with 95% confidence)
- PRD: FR-305, US-33, UAT-23, DATA-10

**Implementation Notes:**
- Owner's time: the campaign runs for hours on the owner's machine and costs no money. If it
  stalls, this is the point to escalate (AGENTS.md: validation that fails in a non-obvious
  way).
- A committed binary is acceptable at this size; no Git LFS. A later champion replaces the
  files and appends to the report's history, so the repository's history is the champion's.
- Never promote from a report that cannot be tied to the candidate's hash: the gate is
  worthless if a different file can ride on it.
- The nightly run stays as it is. Adding the gate to it would change `e2e.yml` and spend
  the private repository's Actions minutes, which needs the owner's OK.
- Standards: Y406, Y416, PY302, PY500, PY507, Z304, Z305, Z309.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-55/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-55-gating-champion`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] The champion and its gating report are committed, and the run is recorded in the
  pull request
- [ ] Documentation updated (reST docstrings; the training page; the bot ladder)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-56: TD-Gammon on the ladder: 0-, 1- and 2-ply bots**

**Issue Type:** Task

**Summary:** TD-Gammon on the ladder: 0-, 1- and 2-ply bots

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-builtin, backend, ai, search, performance

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-56-td-bots-ladder`

**Description:**
Put the champion on the ladder (FR-302). The TD evaluator goes into BG-47's search and
BG-48's fast search, so the arena gets `td-0ply`, `td-1ply` and `td-2ply`, and a server
seat can play them within its deadline. The network is the first evaluator that
vectorises, so this is where BG-48's batching and transposition table are measured on what
they were built for (Risk 2).

**Acceptance Criteria:**
- [ ] The arena registers `td-0ply`, `td-1ply` and `td-2ply` (names fixed in the spec) as
  `SearchPolicy` over `TDEvaluator` with the committed champion; each loads the model once
  and is picklable, so it runs in the process pool like any `Policy` (ADR-012)
- [ ] BG-48's differential properties pass with the TD evaluator: the fast search returns
  the same play as the reference search on generated positions, within the tolerance BG-48
  Q004 allows for values that move with the batch
- [ ] `make bench-search` reports the TD evaluator beside the heuristic one: decisions per
  second at 1 and 2 plies, positions per decision and the table's hit rate; the batching
  gain over a position-at-a-time evaluation is stated
- [ ] Decision times on the fixed benchmark positions set the server defaults: the depth
  and `budget` of a TD seat that meets a 5 s deadline without the fallback, recorded in the
  spec, as BG-48 Q007 did for the heuristic
- [ ] Strength is measured and recorded, as measurements rather than gates: `td-0ply`
  against `heuristic-1ply`, `td-1ply` against `td-0ply`, and `td-2ply` against `td-1ply`,
  in duplicate-dice games, with their intervals; the ladder's order of strength, from Random
  to TD, is stated in the bot-ladder page with the numbers behind it
- [ ] `td-0ply` against `pubeval` is re-run through the arena over 10,000 duplicate-dice
  games and agrees with BG-55's report
- [ ] A short test plays `td-1ply` through a real `PolicyAgent` pool with a deadline and
  sees no fallback on a fixed set of positions
- [ ] Cube and resignation answers follow the baseline until BG-58 plugs `CubeStrategy` in

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/arena/registry.py` (the entries),
  `backend/ai/src/backgammon_ai/search/` (only if the network needs a change there),
  `backend/ai/benchmarks/` (the search benchmark), `Makefile` (`bench-search`)
- `backend/ai/tests/`, `.knowledge/03-ai/` (the ladder, the search page's results)

**Dependencies:**
- Blocks: BG-58, BG-59, BG-63
- Is Blocked By: BG-20, BG-48, BG-53, BG-55
- Related To: BG-47 (the reference search), BG-33 (the PubEval rung it is measured against)

**Testing Requirements:**
- Unit Tests: registration and the bots' names; picklability; a model that is missing or
  corrupt gives a clear error when the bot is built, not at its first decision
- Integration Tests: the differential property with the network; the pool test; a short
  arena run of each TD bot against Random (it must win nearly every game)
- E2E Tests: none
- Manual Testing: the recorded strength runs and the benchmark table on the owner's machine

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI (the ladder: TD network at 0-ply and n-ply)
- Technical Decisions > Decision 12 (the search is a `Policy`, run in the pool)
- Risks and Mitigations > Risk 2
- PRD: FR-302, FR-303, UAT-23

**Implementation Notes:**
- A time-bounded search is not reproducible, so the arena keeps fixed depths and only the
  server uses `budget` (BG-48 Q005).
- The network loaded in every pool worker is about 65 KB: load it in the worker's
  start-up, never once per decision.
- Standards: Y220, Y103, PY102, PY600, PY601, PY604, PY611, Y414, Z305.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-56/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-56-td-bots-ladder`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the bot ladder; the search page; the arena
  page's list of bots)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-57: Arena matches to n points with the cube, and round-robins**

**Issue Type:** Task

**Summary:** Arena matches to n points with the cube, and round-robins

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-builtin, backend, ai, cli, testing

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-57-arena-matches`

**Description:**
Let the arena play what ratings are about: matches. BG-31 plays single money games without
the cube, which is the right measure of checker play and stays the default. This ticket adds
matches to n points, with the cube and the Crawford rule, played from the same seeded dice,
and a round-robin that plays every pair of a list of bots, in parallel processes, with a
report that repeats from its seed. BG-59 builds the ratings on it.

**Acceptance Criteria:**
- [ ] `--length N` plays matches to N points, and `--cube` lets bots double, with a maximum
  cube value (BG-12's default of 64, PRD OQ-13, unless the spec sets one for measurements);
  the Crawford and post-Crawford rules come from the engine's `MatchDecider`; the arena
  reaches no rule of its own
- [ ] The bots' `cube_action` and `respond_double` are asked at every cube decision, with the
  baseline rule for the bots that have only that; nobody resigns, as in BG-31 (resignations
  belong to the server's game)
- [ ] `--duplicate` works for matches: a pair plays the same dice in every game, by game
  number, with the sides swapped, so that luck cancels as it does for single games; the
  report gives the matches won with a Wilson interval, the points per match with its
  interval over pairs, and the games played
- [ ] A round-robin command (proposal: `backgammon-arena roundrobin BOT...`) plays every pair
  of the listed bots for a number of matches, in a schedule that depends only on the seed,
  over a number of worker processes; its report is a table of results by pair and a ranking,
  and the same seed gives the same report whatever the number of workers
- [ ] A machine-readable report (JSON) of every match (bots, sides, score, games, winner) is
  written on request, since BG-59 consumes it
- [ ] BG-31's invocation keeps working: `backgammon-arena heuristic random --games 1000
  --seed 1` prints the same report as before, checked by a golden test (UAT-13)
- [ ] Throughput is measured for matches with the cube and for the round-robin's workers, and
  recorded in the spec; Ctrl-C still reports what has finished

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/arena/` (`cli.py`, `games.py`, `report.py`, a round-robin
  module), `backend/ai/tests/`
- `.knowledge/03-ai/04-arena.md` (matches, the cube and the round-robin)

**Dependencies:**
- Blocks: BG-58, BG-59
- Is Blocked By: BG-12, BG-31, BG-32, BG-33
- Related To: BG-56 (the TD bots that join the field)

**Testing Requirements:**
- Unit Tests: a scripted match with a cube turn, a gammon and the Crawford game; the
  duplicate schedule; the round-robin's schedule and its independence from the number of
  workers; the report's JSON
- Integration Tests: a short round-robin of Random, Heuristic and PubEval, twice with one
  seed and once with another; a match played by a `Policy` and by an `Agent`; the golden
  report of the old invocation
- E2E Tests: none
- Manual Testing: `uv run backgammon-arena heuristic pubeval --length 5 --cube --games 100
  --seed 1 --duplicate`

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI (arena; FIBS ratings from round-robins)
- Technical Decisions > Decision 11: FIBS Rating for Bots
- PRD: FR-209, FR-311, US-23, US-24, OQ-13

**Implementation Notes:**
- Play matches through `MatchDecider` as the server does, so the arena's cube and Crawford
  behaviour cannot differ from the product's (ADR-004).
- Worker processes follow ADR-012's spawn rule; each worker builds its bots from the seed, so
  results never depend on which worker ran a match.
- Standards: Y103, Y220, PY302, PZ113, Y414, Y406, Z304, PY601.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-57/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-57-arena-matches`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the arena page)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-58: CubeStrategy: Janowski for money games, match-equity take points for matches**

**Issue Type:** Task

**Summary:** CubeStrategy: Janowski for money games, match-equity take points for matches

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-builtin, backend, ai, cube

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-58-cube-strategy`

**Description:**
Let the TD bots handle the doubling cube like players, not by BG-32's baseline rule
(FR-304). A `CubeStrategy` turns the network's five probabilities into a double or no
double, and a take or a drop: with Janowski's cube-life interpolation for money games, and
with take points from a match equity table for matches, Crawford and post-Crawford games
included. The strategy is a separate object, so a new one replaces it without touching the
network or the search.

**Acceptance Criteria:**
- [ ] A `CubeStrategy` protocol answers the two cube questions from a match state and the
  position's probabilities: should the side on roll double, and should the side doubled
  take; the TD policies delegate `cube_action` and `respond_double` to it
- [ ] The money-game strategy follows Janowski's model: cubeful equity as an interpolation
  between the dead-cube and the live-cube equity with a cube-life index (value and source
  fixed in the spec), accounting for gammon chances and for the Jacoby rule when it is on;
  tests pin it with hand-worked positions from the literature, among them the dead-cube
  take point of 25% without gammons
- [ ] The match strategy converts the probabilities into match-winning chances with a match
  equity table (a published table, credited; its source and licence checked in the spec) and
  takes or drops by the score; it handles the Crawford game (no doubling), post-Crawford
  games, and a cube that would give the opponent the match; tests cover each case
- [ ] Doubles that the rules forbid are never offered (the cube is dead, the match is
  decided, the side does not own it, the maximum is reached), checked against the engine's
  options on generated matches
- [ ] Measured with BG-57's match play: the TD bot with `CubeStrategy` against the same
  bot with the baseline rule, in duplicate-dice money games with the cube and in matches to
  5 points; the report states points per game and its interval, and the cube strategy does
  not lose to the baseline with 95% confidence (the lower end of the interval at or above
  zero); the spec says what is done if it does
- [ ] Heuristic, PubEval and Random keep the baseline rule, and resignation answers are
  unchanged

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/cube/` (the protocol, the two strategies, the match equity
  table as data), `backend/ai/src/backgammon_ai/search/policy.py` or the TD bots' policy
  (the delegation; fixed in the spec), `backend/ai/tests/`
- `.knowledge/03-ai/` (a page on the cube strategy and its sources)

**Dependencies:**
- Blocks: BG-59, BG-63
- Is Blocked By: BG-12, BG-53, BG-56, BG-57
- Related To: BG-32 (the baseline it replaces for TD), BG-20 (the `Policy` cube methods)

**Testing Requirements:**
- Unit Tests: the hand-worked take and double points; the Crawford and post-Crawford cases;
  the table's lookups and its symmetry (a score and its mirror add up to one); the
  refusals of illegal doubles
- Integration Tests: properties over generated matches: a strategy never offers a double the
  engine would refuse, and its take or drop always matches a legal option; the recorded
  measurement
- E2E Tests: none
- Manual Testing: play a TD bot in the terminal arena with the cube on, and read its
  doubles against a known reference

**Related Sections from Blueprint:**
- Major Components > Component 5: Built-in AI (`CubeStrategy`)
- Technical Decisions > Decision 12
- PRD: FR-304, US-17

**Implementation Notes:**
- Resignation answers are not part of this ticket. ADR-012 allows a later ADR to replace its
  rule with an evaluation; nothing in M4 or M5 needs that (Z113).
- The network's gammon chances are only as good as its training; the spec states the
  bounds the strategy applies to them.
- The strategy is pure: it takes numbers, not a network, so it is testable without one.
- Standards: Y220, Y104, PY102, PY301, Y404, Y414, Z304, Z400.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-58/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-58-cube-strategy`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the cube page; the bot ladder's cube column)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-59: FIBS ratings for bots from round-robins**

**Issue Type:** Task

**Summary:** FIBS ratings for bots from round-robins

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-builtin, backend, ai, ratings

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-59-fibs-ratings`

**Description:**
Rate the built-in bots the way backgammon servers do (FR-209, US-23): with the FIBS formula,
which accounts for the length of the match. A rating run plays a seeded round-robin
(BG-57), updates the ratings in a fixed order, and writes a versioned JSON report with each
bot's rating, its history and its points per game against PubEval with a 95% interval,
which is the data the M5 leaderboard shows. ADR-011 records the formula and why the
ratings are computed offline. People and money games are never rated.

**Acceptance Criteria:**
- [ ] ADR-011 (FIBS rating for bots) is written and accepted. It records the formula (the
  winning chance from the rating difference and the match length, and the change as a
  multiple of the match length's square root times what the result differed from it), the
  starting rating, how the new-player factor is treated for bots, the update order, and why
  ratings are offline (reproducible, no table and no live runner), with the rejected
  alternatives (Elo, Glicko-2, a live server round-robin)
- [ ] A pure ratings module implements the formula and a deterministic update over a list of
  match results in a given order; it has no numpy and no I/O; hand-worked cases pin it
  (equal ratings, a favourite and an underdog, a 1-point and a 9-point match)
- [ ] A rating run (proposal: `backgammon-arena rate BOT...`) plays BG-57's round-robin for
  a number of matches and rounds, applies the results in schedule order, and writes the
  report; the same seed gives the same file byte for byte, whatever the number of workers
  (the done-when of the epic)
- [ ] The report holds, for each bot, its rating, the games and matches behind it and its
  history (each run's date, seed, matches and change); and its points per game against
  PubEval over a number of duplicate-dice games (default fixed in the spec, at least 2,000)
  with the 95% interval; Random and PubEval are in the field, and the ladder order Random,
  Heuristic, PubEval, TD matches the ratings' order
- [ ] A new run appends to the history instead of replacing it, so ratings are kept with
  their changes (DATA-07); the file is versioned (a format number) and validated when read
- [ ] The first report is committed beside the champion (proposed
  `backend/ai/src/backgammon_ai/models/ratings.json`), with the command, seed and timings
  recorded in the pull request; a small seeded run's expected report is a fixture in the
  tests
- [ ] People, money games and outside bots are not rated: the code has no way to add them,
  and the docs say so

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/ratings/` (the formula, the update, the report model and its
  reader and writer), `backend/ai/src/backgammon_ai/arena/cli.py` (the `rate` command),
  `backend/ai/src/backgammon_ai/models/ratings.json`, `backend/ai/tests/`
- `.knowledge/artifacts/architecture/` (ADR-011; the planned list in `architecture.md`),
  `.knowledge/03-ai/` (a page on ratings)

**Dependencies:**
- Blocks: BG-63, BG-71
- Is Blocked By: BG-56, BG-57, BG-58
- Related To: BG-31 (the points-per-game interval), BG-55 (the champion in the field)

**Testing Requirements:**
- Unit Tests: the formula on worked cases; the update order; the report's validation; the
  history's append
- Integration Tests: a short seeded rating run, twice, equal byte for byte and equal with
  one worker and with several; the order of ratings against the known strength order
- E2E Tests: none
- Manual Testing: the full rating run on the owner's machine, with its timings

**Related Sections from Blueprint:**
- Technical Decisions > Decision 11: FIBS Rating for Bots
- Major Components > Component 5: Built-in AI (ratings for bots from round-robins)
- Data Architecture > Data Models (ratings and rating changes)
- PRD: FR-209, FR-313, US-23, DATA-07

**Implementation Notes:**
- Sequential FIBS updates depend on the order of the matches, so the order is part of the
  seed's result and is written into the report; nothing may reorder it.
- The ratings are relative: with every bot starting equal and each match zero-sum, their
  average stays at the starting rating. The leaderboard says so.
- Outside bots can join later by playing ladder bots live over the Bot API; the format
  does not stop it, and no ticket in this plan needs it.
- Standards: PY302, PY105, PY400, Y414, Y404, Y314, Z400.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-59/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-59-fibs-ratings`
- [ ] Tests written and passing; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] The first ratings report is committed and the run is recorded in the pull request
- [ ] Documentation updated (reST docstrings; the ratings page; the bot ladder)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-60: Bot API match reads and matches the operator sets up**

**Issue Type:** Task

**Summary:** Bot API match reads and matches the operator sets up

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-external, backend, api, cli, security

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / External AI lane

**Branch:** `ft/BG-60-bot-match-reads`

**Description:**
Give an outside bot what it needs to find and read its matches without a lobby, which the
MCP tools need (FR-310) and an SDK bot can use too. A bot lists its own matches and reads
any one of them, and the operator can set up a match between two bots from the command line,
so that two outside bots, such as Claude Code and an SDK bot, can play each other. This ticket
adds only what BG-50's final shape lacks, listed in its spec after comparing the two.

**Acceptance Criteria:**
- [ ] A bot lists its own matches, in progress and finished, newest first and page by page:
  the match id, the opponent (a built-in bot or another outside bot), the format, the score,
  whether the bot owes a decision, and the result from the bot's side
- [ ] A bot reads one of its matches: the match view as a decision carries it, the pending
  decision if the bot owes one, and the result when it is over; another bot's match, or a
  guest's, is refused (403 or 404 as the spec fixes, without telling which)
- [ ] `backgammon-bots match` (name fixed in the spec) sets up a match between two bots, an
  outside bot and a built-in bot, or two outside bots, with the match format as options; it
  runs against `BG_DATABASE_URL` like the other commands and refuses without it; the match
  waits for both bots to connect, and the startup sweeper leaves it waiting (BG-36)
- [ ] No HTTP route sets up a match between two outside bots or between a bot and a guest:
  the operator's use case is wired into the command line only, as BG-49's are, and a test
  shows that no route reaches it
- [ ] Both reads ignore cookies and accept only Bearer tokens, count against BG-50's per-token
  limits, and appear in the generated contract; `protocol_version` does not change, since
  the additions are new endpoints
- [ ] The command line's output names the match id and tells each bot's operator what to
  run; a bot that is retired or unknown is refused with a clear message

**Technical Details:**

**Packages and Paths:**
- `backend/server/src/backgammon_server/application/` (the list and read use cases, the
  operator's start-match use case), `api/` (the two routes), `bots_cli.py`
- `backend/protocol/src/backgammon_protocol/` (the bodies), `contracts/openapi.json` and
  `frontend/src/shared/api/generated/` (regenerated, never edited)
- `.knowledge/02-protocol/` (the Bot API page), `backend/server/tests/`

**API Endpoints (if any):** proposed paths; final shapes are fixed in the spec.
- List a bot's matches:
  - Method: GET
  - Path: `/api/v1/bot/matches`
  - Request Schema: a page cursor and size
  - Response Schema: match summaries and the next cursor
  - Status Codes: 200, 401, 422, 429
- Read a bot's match:
  - Method: GET
  - Path: `/api/v1/bot/matches/{id}`
  - Request Schema: none
  - Response Schema: the match view, the pending decision if any, the result if over
  - Status Codes: 200, 401, 403, 404, 429

**Database Changes (if any):**
- None expected: BG-44's history read model and BG-36's query of unfinished matches already
  answer both reads; the spec says if an index is missing.

**Dependencies:**
- Blocks: BG-61, BG-62
- Is Blocked By: BG-49, BG-50
- Related To: BG-51 (the SDK can expose the reads), BG-36 (the sweeper), BG-67 (the live
  arena, which may show an operator's match between built-in bots; not this one)

**Testing Requirements:**
- Unit Tests: the list's paging and result strings; the refusals; the command line's
  arguments and output
- Integration Tests: both reads on both stores; a match between two test bots played to the
  end over the bot socket and over long-poll; a stranger's match refused; no route reaches
  the operator's use case
- E2E Tests: none
- Manual Testing: `backgammon-bots match` against `make db-up`, then two `curl` sessions

**Related Sections from Blueprint:**
- Component 9: MCP Server (finding a game without a lobby); Component 4 (the Bot API)
- Technical Decisions > Decision 5 and Decision 10
- PRD: FR-205, FR-308, FR-310, US-22, US-25, UF-09

**Implementation Notes:**
- This is the whole of "finding a game" on the server side: no challenge, no waiting list,
  no pairing. Two bots meet only because the operator, who runs the server, said so.
- If BG-50's final shape already lists or reads matches, this ticket shrinks to the
  operator's command and the tests that were missing; say so in the spec and do not add a
  second route for the same thing (Z113).
- Standards: Y101, Y102, Y233, PY500, PY507, Y406, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-60/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-60-bot-match-reads`
- [ ] Tests written and passing on both backends; backend coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the Bot API page; the operator's guide)
- [ ] API documented (OpenAPI)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-61: `backgammon_mcp`: the server, its read and act tools and the rules resource**

**Issue Type:** Task

**Summary:** `backgammon_mcp`: the server, its read and act tools and the rules resource

**Effort Estimate:** High (for reference only)

**Labels:** m4, ai-external, mcp, python, ai

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / External AI lane

**Branch:** `ft/BG-61-mcp-server`

**Description:**
Let an LLM client play (Component 9, US-25, US-26). `backgammon_mcp` is a stdio MCP server
built with FastMCP on the MCP Python SDK. It reaches the platform only through the Bot API,
with an ordinary operator-issued token, through the Python SDK's client. It exposes the tools
to read a match and to act in it, and the `backgammon://rules` resource, so a model sees the
position and the legal plays and can only choose among them.

**Acceptance Criteria:**
- [ ] `sdk/mcp/` joins the uv workspace as `backgammon-mcp`, with a `backgammon-mcp` console
  script that serves MCP over stdio; it depends on `backgammon_bot` and the MCP SDK, and
  import-linter forbids it to import the server, which it reaches only over the network
  (ADR-002)
- [ ] It reads `BG_BOT_TOKEN` (required) and `BG_SERVER_URL` (default `http://localhost:8000`)
  from the environment, checks the token at start with `GET /api/v1/bot/me`, and exits with
  a clear message on stderr when the token is missing, invalid or revoked; nothing but MCP
  frames goes to stdout
- [ ] Read tools: `get_match_state` returns the position as text a model can read (points
  with their checkers, the bar, borne off, pip counts, the dice, the cube and its owner, the
  score and the Crawford state, whose turn it is) and as structured content; `list_legal_plays`
  returns the numbered legal plays with their notation; both are read-only tools by their
  annotations
- [ ] Act tools: `roll_dice`, `make_play`, `offer_double`, `respond_to_double`,
  `offer_resignation` and `respond_to_resignation` send the matching Bot API command with a
  UUIDv7 `cmd_id` and the current `turn_id`; `make_play` takes a play id or its notation; an
  action the rules or the turn do not allow is refused with a tool error that says why and
  lists what is allowed, and is never applied (US-26)
- [ ] The resource `backgammon://rules` describes the rules a model needs: the board and
  its notation, the dice and how plays are written, the cube, gammons and backgammons, the
  Crawford rule, resignations and what the server decides; it states that the legal plays
  come from the server and are the only ones accepted
- [ ] A command that was sent and not answered (a timeout, a dropped connection) is repeated
  with the same `cmd_id`, so it is applied once; a 429 becomes a tool error with the wait it
  asks for, never a retry loop
- [ ] The token and the server's replies' secrets appear in no tool result, log line or error
  message; a test searches the whole output of a scenario for a planted token
- [ ] Tests use an in-memory fake of the Bot API and an MCP client session connected in
  memory, so they run without a server

**Technical Details:**

**Packages and Paths:**
- `sdk/mcp/` (`pyproject.toml`, `src/backgammon_mcp/`, `tests/`, `README.md`)
- Root `pyproject.toml` (workspace member, pytest paths, import contracts, mypy), `uv.lock`
- `.knowledge/03-ai/` (a page on the MCP server and its tools)

**Dependencies:**
- Blocks: BG-62
- Is Blocked By: BG-51, BG-60
- Related To: BG-50 (the commands it sends), BG-19 (the protocol's models)

**Testing Requirements:**
- Unit Tests: the text rendering of a position on fixture matches; each tool's mapping to a
  command; every refusal; the idempotent retry; the stdout rule; the secret scan
- Integration Tests: an MCP client session in memory plays a match against the fake Bot API
  to its end through the tools alone
- E2E Tests: BG-62 runs the real stack
- Manual Testing: inspect the tools with an MCP inspector client against a local server

**Related Sections from Blueprint:**
- Major Components > Component 9: MCP Server
- Integration Points > Internal Integrations > Bot SDK and MCP server ↔ Server; External
  Integrations > MCP clients
- Technical Decisions > Decision 2 (only over the network) and Decision 10
- PRD: FR-308, FR-310, INT-06, US-25, US-26

**Implementation Notes:**
- Tools are verbs a model can use blind: names, arguments and errors are written for a
  language model, with the legal alternatives in every refusal.
- A tool call is one Bot API call and keeps no match state beyond the last decision's
  `turn_id`; the server stays the authority (ADR-003), and the MCP server never works out a
  legal play itself.
- Check the exact MCP SDK and FastMCP bindings when this is implemented (RISK-11); fake-client
  tests and pinned versions keep a change in them cheap.
- New dependencies must have been released at least 14 days earlier.
- Standards: Y104, Y114, Y103, PY102, PZ113, PY507, Y406, Z200, Z303.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-61/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-61-mcp-server`
- [ ] Tests written and passing; coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green
- [ ] Documentation updated (reST docstrings; the tool reference; `AGENTS.md` project
  structure lists `sdk/mcp/`)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-62: MCP game finding and the Claude Code acceptance run**

**Issue Type:** Task

**Summary:** MCP game finding and the Claude Code acceptance run

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, ai-external, mcp, python, testing, docs

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / External AI lane

**Branch:** `ft/BG-62-mcp-game-finding`

**Description:**
Finish the MCP server by letting a model start and find games without a lobby, then prove it
plays a whole match. `start_match` starts a match against a built-in bot, `list_matches`
shows the bot's own matches (the operator's too, from BG-60), and `wait_for_turn` waits on the
long-poll until the model owes a decision. The proof is automated, over a real stdio
subprocess and a real server, and, once the owner approves, a recorded run with Claude Code.
The ticket also adds the operator's copy-ready snippets.

**Acceptance Criteria:**
- [ ] `start_match` takes a built-in opponent and a match format and starts a match through
  `POST /api/v1/bot/matches`; an unknown opponent is refused with the names the server
  accepts; `list_matches` lists the bot's matches through BG-60's read, in progress or
  finished, so a model that lost its context can resume
- [ ] `wait_for_turn` takes a match id and a timeout of at most 30 seconds and answers with
  the decision the model owes (the position and the legal plays), or that the match is over
  with its result, or that nothing is owed yet; it never blocks longer than its timeout
- [ ] The planned `list_challenges`, `create_challenge` and `accept_challenge` do not exist,
  and the docs say why: a match between two outside bots is set up by the operator with
  `backgammon-bots match` and found with `list_matches`
- [ ] An automated acceptance test starts the real server as a separate process over
  PostgreSQL in a testcontainer, as BG-51's does, issues a bot and a token with BG-49's
  command, spawns `backgammon-mcp` as a subprocess, and drives it over stdio with an MCP
  client through the tools alone (`start_match`, `wait_for_turn`, `get_match_state`,
  `list_legal_plays`, `roll_dice`, `make_play`, and the cube tools when offered) until a
  match against the Random bot ends; like BG-35's suite it is skipped locally without Docker,
  with the reason, and always runs in CI
- [ ] A second test shows that a model's mistakes are survivable: an illegal play, a play
  from a stale turn, and an action out of turn each get a tool error and leave the match
  unchanged
- [ ] `backgammon-bots snippets` (name fixed in the spec) prints ready-to-copy snippets, one
  for the Python SDK and one for registering the MCP server (`claude mcp add --env
  BG_BOT_TOKEN=... backgammon -- uv run backgammon-mcp`), with a placeholder where the token
  goes, never a real token (FR-316, US-20)
- [ ] An MCP page in the AI chapter gives the registration command, the tools, a sample
  transcript and the operator's steps; UAT-22's run with Claude Code is recorded in the pull
  request once the owner has approved registering the server, and until then the pull
  request says that this run is pending, not passed

**Technical Details:**

**Packages and Paths:**
- `sdk/mcp/src/backgammon_mcp/` (the three tools), `sdk/mcp/tests/` (the stdio acceptance
  test)
- `backend/server/src/backgammon_server/bots_cli.py` (the snippets command)
- `.knowledge/03-ai/` (the MCP page), `.knowledge/02-protocol/05-bot-tokens.md` (a pointer)

**Dependencies:**
- Blocks: completion of EPIC-04-TD-GAMMON-MCP (the MCP criterion)
- Is Blocked By: BG-60, BG-61
- Related To: BG-56 (a stronger built-in opponent, once seated on the server), BG-63 (the
  catalogue widens the opponents `start_match` accepts, with no change here)

**Testing Requirements:**
- Unit Tests: each tool's mapping and refusals against the fake Bot API; the timeout bound;
  the snippets' output and that it never holds a token
- Integration Tests: the stdio acceptance test above; the mistakes test; stdout holds only
  MCP frames
- E2E Tests: the acceptance test is the end-to-end test
- Manual Testing: the Claude Code run (owner), recorded; a second run where the operator
  sets up a match between the MCP bot and the SDK's example bot

**Related Sections from Blueprint:**
- Major Components > Component 9: MCP Server
- Open Questions (finding a game over MCP without a lobby)
- Success Metrics > Business Metrics (Claude Code over MCP finishes a match)
- PRD: FR-310, INT-06, US-20, US-25, US-26, UF-09, UAT-22

**Implementation Notes:**
- Owner approval: registering `backgammon-mcp` in Claude Code is the owner's step, and
  company policy requires IT/Security approval. Neither the pull request nor an agent registers
  it. The automated stdio test is the evidence until then, and UAT-22 stays open.
- The long-poll fits a model: it cannot hold a socket, and `wait_for_turn` returns before
  any client-side tool timeout.
- A model that never answers must not stall a match forever: whether an abandoned match
  times out is the Bot API's rule (BG-50's limits); this ticket documents it.
- Standards: Y406, Z301, Z302, Z304, Y412.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-62/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-62-mcp-game-finding`
- [ ] Tests written and passing; coverage at least 90%
- [ ] `make check` passes and `ci-ok` is green, with the acceptance test running in CI
- [ ] The Claude Code run is recorded, or the pull request says it awaits the owner
- [ ] Documentation updated (reST docstrings; the MCP page; the operator's guide)
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

---

- [ ] **BG-87: TD model variants: expert inputs, larger and deeper networks, named models**

**Issue Type:** Task

**Summary:** TD model variants: expert inputs, larger and deeper networks, named models

**Effort Estimate:** High (for reference only)

**Labels:** m4, ai-builtin, backend, ai, training

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `ft/BG-87-td-variants`

**Description:**
The owner asked to improve the TD methodology without replacing the champion: add the
hand-crafted inputs that strong programs use (pips, blots and their exposure, escapes,
primes, anchors, home-board strength and more), a larger network and a network with two
hidden layers, each as a model of its own with a name that says how it differs. This ticket
builds the machinery and proves it learns; BG-88 runs the full trainings and the
comparison. The champion, its files, its bots and the server's catalogue do not change.

**Acceptance Criteria:**
- [ ] ADR-019 (TD model variants: encodings, architectures, naming, and how variants are
  compared) is written and accepted
- [ ] A second encoding, `expert-v1`, is the 196 raw inputs and 33 hand-crafted ones (15 for
  each side from its own point of view, and 3 shared: contact, the race lead, the pip
  ratio). Each is normalised to about 0 to 1, and the batch encoder needs no Python loop
  for each position
- [ ] The shots on blots and the escapes of the encoding agree with the engine's
  `legal_plays` on positions of real games: escapes exactly, shots but for the rule that a
  player must use both dice, whose rate and direction are recorded (the count can only
  over-count)
- [ ] `TDNetwork` takes any number of inputs and hidden units and an optional second hidden
  layer; the learner's hand-written backward pass and traces, flip trick included, work for
  both shapes, with the proof tests extended (finite differences on every parameter, the
  worked game, the independent learner); the champion's outputs do not change by a bit
- [ ] The manifest records the encoding and the layers (format 3); the loader still reads
  the champion's format 2 unchanged
- [ ] `backgammon-train` takes `--encoding` and `--hidden-layers` (`--hidden-units` stays as
  an alias, so old run folders resume); `backgammon-gate` plays any model head to head;
  `backgammon-promote --name` writes `models/<name>/` and never the champion's folder
- [ ] The five names are fixed (`td-raw-80`, an alias of the champion, `td-raw-160`,
  `td-expert-80`, `td-expert-160`, `td-expert-deep`) and the arena has `<name>-0ply`,
  `-1ply` and `-2ply` for each model whose folder exists
- [ ] A smoke training of about 2,000 games for each of the four new shapes learns, with its
  speed in games per second recorded; no trained weights are committed

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/td/` (`expert.py`, `encodings.py`, `network.py`, `model.py`,
  `evaluator.py`), `backend/ai/src/backgammon_ai/model_names.py`,
  `backend/ai/src/backgammon_ai/arena/registry.py`
- `backend/training/src/backgammon_training/` (`weights.py`, `learner.py`, `settings.py`,
  `selfplay.py`, `campaign.py`, `cli.py`, `gating.py`, `promotion.py`, `gating_cli.py`)
- `.knowledge/artifacts/architecture/` (ADR-019), `.knowledge/03-ai/19-td-variants.md`

**Dependencies:**
- Blocks: BG-88
- Is Blocked By: BG-53, BG-54, BG-55, BG-56
- Related To: BG-58 (the cube strategy reads any model's chances), BG-63 (the server's
  catalogue gets variants in BG-88)

**Testing Requirements:**
- Unit Tests: every expert input on hand-built positions; the layers and the formats; the
  two-layer gradient by finite differences; the flags, the gate and the promotion
- Property Tests (Hypothesis): every value within its bounds; swapping the sides swaps the
  blocks; the raw block equals `tesauro-196-v1`; a row of a batch is the row alone
- Integration Tests: the shots and escapes against `legal_plays` on seeded real games
- E2E Tests: none
- Manual Testing: four smoke trainings and a 200-game check against PubEval and Random

**Related Sections from Blueprint:**
- Technical Decisions > Decision 6: TD-Gammon Training in numpy
- Major Components > Component 5: Built-in AI

**Implementation Notes:**
- Speed matters: the encoding runs on every candidate position, thousands for each game;
  it is computed in batches with 64-bit masks over the 21 distinct rolls.
- The champion is not touched: its folder, its manifest and the bots `td-0ply`, `td-1ply`
  and `td-2ply` stay as they are, and so do the server's `bot-td-*`.
- Standards: PY301, PY302, PY400, Y414, Y415, Z300, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-87/`
- [ ] Code implemented test-first (Y415) and reviewed in a pull request from
  `ft/BG-87-td-variants`
- [ ] Tests written and passing; the engine at 100% branch coverage and the AI and training
  packages at their gates
- [ ] `make check` passes
- [ ] The smoke trainings and the speeds are recorded in the spec
- [ ] Documentation updated (reST docstrings; the variants page; the AI chapter's index)
- [ ] ADR written and accepted
- [ ] No linter errors
- [ ] Meets acceptance criteria

---

- [ ] **BG-88: Train, compare and promote the TD variants**

**Issue Type:** Task

**Summary:** Train, compare and promote the TD variants

**Effort Estimate:** High (for reference only; hours of training on the owner's machine)

**Labels:** m4, ai-builtin, ai, training, ratings

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 TD-Gammon and the MCP server / Built-in AI lane

**Branch:** `test/BG-88-td-variants-campaign`

**Description:**
Run the full campaign of the variants BG-87 built, so that only the variable under test
changes between a variant and the champion, and write down which ones are better. Each
variant is trained for 300,000 games from seed 1, with the champion's schedule (lambda 0.7,
the rate falling from 0.1 to 0.01 over the 300,000 games, initial weights in plus or minus
0.1): `td-raw-160` changes only the width, `td-expert-80` only the inputs, `td-expert-160`
both, and `td-expert-deep` the inputs and a second hidden layer of 64 units after 128.
Plan:
1. Train the four, one or two at a time, under `nice`, the owner's machine free for other
   work; each run keeps its curve against PubEval on the same dice.
2. Gate each at 10,000 duplicate-dice games against PubEval and against the champion.
3. Measure the speed of each model's bots at 0 and 1 ply.
4. Play a round-robin and compute FIBS ratings with the models in the field.
5. Promote each to its named folder, `models/<name>/`, on its report.
6. Add the best ones to the server's catalogue as new bots beside the current ones.
7. Write a report page with the verdict.

**Acceptance Criteria:**
- [ ] The four runs are 300,000 games each from seed 1, with the champion's settings but the
  variable under test; their learning curves against PubEval, on the same dice, are kept
  and plotted in the report
- [ ] Each model has a 10,000-game duplicate gate against PubEval and one against the
  champion, with the report files; a model that fails the PubEval gate is not promoted
- [ ] Each promoted model is committed in `models/<name>/` with its gating report; the
  champion's folder is byte for byte as before
- [ ] The speed of each model's bots at 0 and 1 ply is measured and recorded (decisions a
  second), beside the champion's
- [ ] A seeded round-robin and FIBS ratings place the variants on the ladder; the committed
  ratings report gains their rows
- [ ] The best variants are added to the server's bot catalogue under new keys, beside the
  current `bot-td-*`, which do not change, with the catalogue's tests and the bot picker
  showing them; the decision, and its cost in decision time, are written down
- [ ] A report page in the AI chapter gives the verdict: which change helped (width, the
  inputs, depth), by how much, with the intervals, and what it costs in speed

**Technical Details:**

**Packages and Paths:**
- `backend/ai/src/backgammon_ai/models/<name>/` (the promoted models and their reports),
  `backend/ai/src/backgammon_ai/models/ratings.json`
- `backend/server/src/backgammon_server/infrastructure/catalogue.py` and the protocol's
  catalogue vocabulary, for the new bot keys
- `.knowledge/03-ai/` (the report page, the champion and ladder pages)

**Dependencies:**
- Blocks: none
- Is Blocked By: BG-87
- Related To: BG-59 (ratings), BG-63 (the catalogue), BG-83 (the tournament report)

**Testing Requirements:**
- Unit Tests: the catalogue's tests for the new keys
- Integration Tests: the arena bots of each promoted model play a short game
- E2E Tests: none beyond the existing stack suite
- Manual Testing: the campaign itself, on the owner's machine, with its timings

**Related Sections from Blueprint:**
- Technical Decisions > Decision 6: TD-Gammon Training in numpy
- Major Components > Component 5: Built-in AI

**Implementation Notes:**
- The campaign is long: about 6 hours for a model of 80 units and more for the larger
  ones (BG-87 records the games a second of each shape). A run saves a checkpoint every
  1,000 games and resumes exactly, so it can stop at any time.
- One process for each run, one or two runs at a time, so the machine stays usable.
- A variant is promoted on its gate against PubEval, as the champion was; whether it
  also beats the champion is the result, not a condition.
- Costs of money: none. No model is called over a network.
- Standards: Y404, Z304.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-88/`
- [ ] The four campaigns run, gated and promoted, with their reports committed
- [ ] The catalogue's new bots are tested and the picker shows them
- [ ] `make check` passes
- [ ] The report page is written, with the verdict
- [ ] No linter errors
- [ ] Meets acceptance criteria

- [ ] **BG-93: Keep training the best networks to a million games, graded by GNU Backgammon**

**Issue Type:** Task

**Summary:** Keep training the best networks to a million games, graded by GNU Backgammon

**Effort Estimate:** Medium (for reference only)

**Labels:** m4, built-in-ai, td, training, report

**Parent Epic:** EPIC-04-TD-GAMMON-MCP (M4 TD-Gammon and the MCP Server)

**Milestone / Lane:** M4 / Built-in AI lane

**Branch:** `ft/BG-93-longer-training`

**Description:**
BG-88's caveat said 300,000 games and one schedule were the only ones tried. The owner asked
how good the networks can get: TD Expert Deep and TD Expert 80 resume from their exact
300,000-game states and play on to 1,000,000 games at the final rate, with a snapshot every
50,000 games; GNU Backgammon (BG-92) grades every snapshot on the same positions at 0 and
1 ply (and the first and last at 2 plies), each is gated against its parent, and a network
that passes is added beside the others, never in the champion's place.

**Acceptance Criteria:**
- [ ] Both runs resumed exactly and played to 1,000,000 games, under `nice`, with snapshots
- [ ] A learning curve of each, graded by GNU Backgammon on the same positions
- [ ] Each gated against its 300,000-game parent; one that passes promoted under a new name
- [ ] The best network played against GNU Backgammon's world-class setting

**Dependencies:**
- Depends on: BG-88 (the runs), BG-92 (the GNU Backgammon judge)

**Paths:**
- Spec and plan: `.knowledge/artifacts/tickets/BG-93/`; the report: `.knowledge/03-ai/25-longer-training.md`; the figures: `.knowledge/03-ai/extras/td-long-2026-12/`; the model: `backend/ai/src/backgammon_ai/models/td-expert-deep-1m/`.

**Definition of Done:**
- [ ] `/spec` and `/plan` written in `.knowledge/artifacts/tickets/BG-93/`
- [ ] The report page is written, with the verdict
- [ ] `make check` passes
- [ ] Meets acceptance criteria

---
