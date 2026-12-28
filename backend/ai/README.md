# backgammon-ai

The backgammon bots, built on `backgammon-engine` and, for the TD network, numpy. They play as seats in the server's matches, and offline in the arena, in searches and in training.

The package defines two contracts and the vocabulary they share (ADR-012):

- a `Policy` is synchronous and CPU-only: it chooses a play, decides whether to double, and takes or drops a double;
- an `Agent` is the asynchronous seat contract: `decide(DecisionRequest)` returns a `Decision`.

It also provides:

- `pending_decision()`, which builds the request a match awaits from a seat, and `to_command()`, which turns a decision into the engine's command;
- the rule by which policy bots answer resignation offers;
- `RandomPolicy`, the first bot, and `HeuristicPolicy`, the first real one, which plays the play a hand-written evaluation scores best and is every agent's fallback;
- `PubEvalPolicy`, which plays by PubEval, the benchmark evaluation that Gerald Tesauro published in 1993; its weights ship verbatim in `policies/pubeval_weights.py`, and `policies/pubeval.py` follows the reference step by step;
- `baseline_cube_action` and `baseline_double_response`, the cube rule the M2 policy bots share, which the TD bots replace with a cube strategy;
- the cube strategy (`backgammon_ai.cube`, BG-58), which needs no numpy: the `CubeStrategy` port, which answers whether to double and whether to take from a `CubeSituation` and the position's `Chances`; `JanowskiStrategy`, Janowski's model of the cube for money games with a cube-life index of 0.68, gammons and the Jacoby rule; `MatchStrategy`, the same lines in match-winning chances from the Kazaross-XG2 `MatchEquityTable`, with the Crawford and post-Crawford games; and `StandardStrategy`, which picks one by the game. `CubePlayer` (in the search) gives a `SearchPolicy` its cube decisions from a strategy and the network's chances;
- the n-ply search (`backgammon_ai.search`): the `Evaluator` contract, which values positions for their side on roll as a cubeless equity, `Expectiminimax` over the 21 distinct rolls with a top-k filter, the reference; `FastExpectiminimax`, which gives its values sooner, with a chance node's positions in one evaluator call, a bounded `TranspositionTable` and iterative deepening within a time budget; and `SearchPolicy`, the search as a bot; the evaluators (`backgammon_ai.evaluators`) adapt the heuristic's evaluation (`HeuristicEvaluator`, calibrated on self-play games) and PubEval's (`PubEvalEvaluator`);
- the TD network (`backgammon_ai.td`, ADR-013): Tesauro's 196 inputs from the side on roll (`encode`, `encode_batch`), a 196-80-5 `TDNetwork` with a forward pass vectorised over a batch in float64, its five outputs (`Probabilities`, the clamp and the cubeless equity), its model files (`save_model` and `load_model`: `weights.npz` and a versioned `manifest.json`, written deterministically and read strictly), `TDEvaluator`, which the search plays on unchanged, and `td_policy`, the TD bot of the ladder: the search over the committed champion, whose model `champion_evaluator()` loads once per process (BG-56); it is the only part of the package that imports numpy, and training it is the `backgammon_training` package's (`backend/training`, BG-54);
- `PolicyPool` and `PolicyAgent`, which run any policy in spawned worker processes, within a deadline, with a fallback policy, so a thinking bot never blocks the server;
- `play_notation` and `find_play`, which write plays in backgammon notation and find the legal play a text names;
- the LLM opponents (`backgammon_ai.llm`), behind the optional `llm` extra (`pip install "backgammon-ai[llm]"`): `ClaudeAgent` and `OpenAIAgent` (BG-82), two providers of one `LlmAgent`, ask Claude through the Anthropic SDK or ChatGPT through the OpenAI SDK for each play with a real choice, in one structured call, and the heuristic bot plays whenever the model cannot; they need `BG_ANTHROPIC_API_KEY` or `BG_OPENAI_API_KEY`, and `BG_CLAUDE_KILL_SWITCH` or `BG_OPENAI_KILL_SWITCH` turns them off (ADR-014); `llm/pricing.py` prices a call's tokens for each model, and the arena has a bot for each model (`claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2`, `gpt-6-3-astra`, `gpt-6-luna`, and `claude` and `chatgpt`, which read their model from a variable), which `--record DIR` writes game by game as gzipped JSON Lines, replayable with the engine, under a spend cap (`--max-spend-usd`, 100 US dollars by default for the owner's 100 euros a day; `--env-file` loads the keys without showing them);
- the arena (`backgammon_ai.arena`) and its `backgammon-arena` command, which pit two registered bots against each other offline, with seeded dice, in single money games, in money games or matches to n points with the doubling cube (`--cube`, `--length`), or let a person play one from the terminal; `backgammon-arena roundrobin` plays every pair of several bots over worker processes, in a schedule fixed by the seed, and writes a versioned JSON log of every match for the ratings (BG-59):

  ```bash
  uv run backgammon-arena random random --games 1000 --seed 1
  uv run backgammon-arena heuristic random --games 1000 --seed 1
  uv run backgammon-arena pubeval heuristic --games 1000 --seed 1 --duplicate
  uv run backgammon-arena heuristic-1ply heuristic-0ply --games 1000 --seed 47 --duplicate
  uv run backgammon-arena heuristic-2ply heuristic-1ply --games 40 --seed 248 --duplicate
  uv run backgammon-arena td-0ply pubeval --games 10000 --duplicate --seed 0
  uv run backgammon-arena td-1ply td-0ply --games 3000 --duplicate --seed 56
  uv run backgammon-arena td-0ply td-0ply-baseline --length 5 --cube --matches 4000 --duplicate --seed 581
  uv run backgammon-arena heuristic pubeval --length 5 --cube --games 40 --seed 1 --duplicate
  uv run backgammon-arena roundrobin random heuristic pubeval --length 5 --cube --matches 40 --duplicate --seed 1 --json matches.json
  uv run backgammon-arena ratings matches.json --out ratings.json --date 2026-12-25
  uv run backgammon-arena human heuristic
  BG_ANTHROPIC_API_KEY=... uv run backgammon-arena claude heuristic --games 2
  uv run backgammon-arena gpt-6-luna claude-haiku-5-5 --games 2 --env-file .env --record runs/ --max-spend-usd 2
  uv run backgammon-arena roundrobin claude-haiku-5-5 td-1ply --money --duplicate --games 20 --workers 8 --env-file .env --record runs/ --max-spend-usd 5
  uv run backgammon-arena llm-report runs/ --judgments judgements.jsonl.gz --results results.json
  ```

  `roundrobin --money` plays single money games for each pair, many at once for LLM bots (BG-83); `llm-report` reads the records alone and reports each bot's points per game, the head-to-head records, what each model cost and how long it took, and the equity each of its plays gave away against the TD champion's judgement. `--strategy rag|primer` gives the LLM bots strategy notes to read (BG-86): an original corpus in `src/backgammon_ai/llm/strategy/` and a BM25 retriever over a description of the position; `none` is the default, and the report compares a bot with and without notes. `--strategy-corpus PATH` makes `rag` look in a folder of sections of your own instead (BG-90): `make book-corpus` cuts the scanned books in the git-ignored `documents/` folder into such folders (`scripts/book_ocr.py`, `scripts/book_corpus.py`, `llm/strategy/books.py`), and nothing derived from a book is ever committed.

The bots' FIBS ratings (`backgammon_ai.ratings`, BG-59, ADR-011) are pure functions of a round-robin's matches: `win_probability` and `stake` are the formula, which accounts for the match length, `ramp` is the factor on a newcomer's changes, and `rate_matches` applies the results in the order given, so the order is part of the result. `RatingsReport` is the versioned JSON report (`read_report` validates it, `add_run` appends a run to the history); `backgammon-arena ratings LOG` rates a log that `roundrobin --json` wrote and measures each bot's points per game against PubEval. The first report is committed in `src/backgammon_ai/models/ratings.json`, for the server's catalogue and leaderboard. Only bots are rated, never people, money games or outside bots.

`make bench-search` times the search on seeded game positions, with the heuristic evaluator and with the committed champion (the batching gain among its results), then the evaluators on batches of 300 (`backend/ai/benchmarks/search_benchmark.py`).

The TD network's first champion is committed in `src/backgammon_ai/models/champion/` (BG-55): 65 KB of float32 weights, a format 2 manifest with the summary of the gate it passed (+0.387 points a game against PubEval, over 10,000 duplicate-dice games) and the gating report. `backgammon_ai.td.load_champion()` loads it, and the arena's `td-0ply`, `td-1ply` and `td-2ply` (BG-56) play it at 0, 1 and 2 plies. Models that differ from it (the expert inputs, wider and deeper networks, BG-87) get folders of their own beside it and three arena bots each. More arrives with milestone M4 and later: the cube strategy (M4); the search bots, the TD bots and the Claude opponent in the product, with their budgets (M5).

See ADR-012, ADR-013 and ADR-014 in `.knowledge/artifacts/architecture/` and the `.knowledge/03-ai/` chapter for the design.
