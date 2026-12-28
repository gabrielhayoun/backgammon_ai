# Spec: The LLM players with the engine: its advice, solved examples, or its play to explain, and a full tournament of the trained networks

**File:** `.knowledge/artifacts/tickets/BG-91/spec.md`
**Task ID:** BG-91
**Created:** 2026-12-28
**Status:** Implemented

---

## Overview

- **Summary.** BG-86 and BG-90 gave the LLM players knowledge: notes written for this project, a book, and (the owner's last test, recorded here) notes written from free expert articles. None of it closed the gap to TD-Gammon: the models lose 54 to 83 thousandths of a point a move against the judge, TD-Gammon about 0.2. The owner's next question is about roles: what does an LLM do best when it is given the right tool? Three new strategies hand the model an engine's work instead of knowledge, and a tournament of the trained networks settles which engine is best.
- **The three roles.**
  - **`advice`: the LLM decides, with the tool.** The decision's message carries the engine's top three plays, each with the equity it expects and its chances of a win and of a gammon. The model chooses, and may overrule the engine.
  - **`examples`: the LLM decides, with solved cases.** The message carries the three positions closest to the decision's, with the same roll, from a bank of positions an engine ranked, each with its best play and what the next best gives away.
  - **`explain`: the tool decides, the LLM explains.** The engine's first play is always played; the model's comment explains it to a person learning the game, in at most twenty-five words.
- **Owner's rules.** Spend stays within the 100-dollar day, the keys are read only through `--env-file`, every game is recorded, no Docker, and browsers stay silent (none is used here).

## Success Criteria

- **S001-OPTIONS**: `--strategy advice|examples|explain`, `--advisor BOT` and `--examples-bank PATH` on `series` and `roundrobin`; a wrong pairing (an advisor without `advice` or `explain`, a bank without `examples`, `examples` without a bank) is a usage error before any call.
- **S002-AGENT**: `advisor=` and `examples=` on `LlmAgent` and both factories; the agent's package imports no network (`backgammon_ai.advice` holds the two protocols).
- **S003-EXPLAIN**: under `explain`, the engine's first play is played on an answer naming another play and when the call fails; the model's comment is kept.
- **S004-RECORDS**: a record's header names the advisor by its bot's name and a hash of its model's manifest, the bank by its file's name and a hash of the file; the report labels the bots `MODEL [advice:td-expert-deep-1ply]` and so on.
- **S005-BANK**: a script writes the bank from recorded games of two TD bots on their own seed, never from the games it is tested on.
- **S006-EXPERIMENT**: the stages below are recorded, judged by BG-83's judge and reported beside the earlier conditions, with the cost of each role.
- **S007-TOURNAMENT**: the ten bots of the five networks, at 0 and 1 ply, play every pair in cubeless money games in duplicate pairs, with 95% intervals.

## Experiment design (fixed before any game)

- **Opponent and dice.** `td-expert-deep-1ply`, the owner's choice of the expert network; cubeless money games in duplicate pairs from seed 20261228.
- **The advisor.** `td-expert-deep-1ply` by default: the same network as the opponent, so a model that always follows it plays the mirror match, and its points per game measure only what its own choices add or cost. Haiku also plays with the champion at 1 ply and with `td-expert-80` at 0 ply as its advisor, to show what the tool's quality does.
- **Stages.** Haiku 60 games each with the three advisors and alone; Sonnet 32 and Opus 20 with the default advisor; Haiku 60, Sonnet 24 and Opus 16 with examples; Haiku 4 and Opus 4 explaining.
- **Measures.** Points per game with intervals; the equity lost per move against the judge (the champion at 1 ply) and its share of best plays; how often the model plays the advisor's first play, and what its overrides cost; the cost per game and per decision.
- **The bank.** 240 games of `td-expert-deep-1ply` against `td-expert-80-1ply` from seed 99, every decision with a choice ranked by `td-expert-deep-1ply`.

## Test Strategy

- Unit tests (`backend/ai/tests/test_llm_aids.py`): the three system prompts; the analysis and examples text; the agent's three modes over in-memory clients; the advisor on the committed networks (every play ranked once, the book opening first); the bank's likeness, its reading and its writing from recorded games; the arena's options and bots.
- Manual: the stages and the tournament, with the owner's keys, under the daily cap.

## Risks

- **The judge is one network.** The champion at 1 ply judges an advisor that is another network: following `td-expert-deep-1ply` costs some equity by the champion's measure. The tool-alone baseline is the opponent's own moves, judged the same way.
- **Few games.** Points per game of the stronger models rest on 20 to 32 games; the equity lost per move, over about a thousand decisions a stage, is the sensitive measure.

## Results

See `.knowledge/03-ai/23-llm-with-the-engine.md`.
