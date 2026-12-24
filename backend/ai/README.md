# backgammon-ai

The backgammon bots, built on `backgammon-engine`. They play as seats in the server's matches, and offline in the arena, in searches and in training.

The package defines two contracts and the vocabulary they share (ADR-012):

- a `Policy` is synchronous and CPU-only: it chooses a play, decides whether to double, and takes or drops a double;
- an `Agent` is the asynchronous seat contract: `decide(DecisionRequest)` returns a `Decision`.

It also provides:

- `pending_decision()`, which builds the request a match awaits from a seat, and `to_command()`, which turns a decision into the engine's command;
- the rule by which policy bots answer resignation offers;
- `RandomPolicy`, the first bot;
- `PubEvalPolicy`, which plays by PubEval, the benchmark evaluation that Gerald Tesauro published in 1993; its weights ship verbatim in `policies/pubeval_weights.py`, and `policies/pubeval.py` follows the reference step by step;
- the baseline cube rule that the M2 policy bots share until the cube strategy of M4 (`policies/cube_baseline.py`);
- `PolicyPool` and `PolicyAgent`, which run any policy in spawned worker processes, within a deadline, with a fallback policy, so a thinking bot never blocks the server;
- `play_notation` and `find_play`, which write plays in backgammon notation and find the legal play a text names;
- the arena (`backgammon_ai.arena`) and its `backgammon-arena` command, which pit two registered bots against each other offline, with seeded dice, or let a person play one from the terminal:

  ```bash
  uv run backgammon-arena random random --games 1000 --seed 1
  uv run backgammon-arena pubeval random --games 1000 --seed 1 --duplicate
  uv run backgammon-arena human random
  ```

More arrives with milestone M2 and later: the heuristic bot, and the Claude opponent behind an optional `llm` extra (M2); n-ply search (M3); the TD-Gammon network and its cube strategy (M4).

See ADR-012 in `.knowledge/artifacts/architecture/` and the `.knowledge/03-ai/` chapter for the design.
