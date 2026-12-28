# Spec: Train, compare and promote the TD variants

**File:** `.knowledge/artifacts/tickets/BG-88/spec.md`
**Task ID:** BG-88
**Created:** 2026-12-27
**Author:** Hayoun-Gabriel
**Status:** Implemented (the protocol was fixed before any training; the departures from it are in Results)

---

## Overview

- **Summary.** Run the campaign that BG-87 prepared, so that only the variable under test changes between a variant and the champion, and write down which variants are better:
  - four trainings of 300,000 games each, from seed 1, with the champion's schedule (Q001);
  - their learning curves against PubEval on the same dice (Q002);
  - two gates for each, at 10,000 duplicate-dice games and 0 plies: against PubEval and head to head against the champion (Q003);
  - the speed of every model's bots at 0 and 1 ply, beside the champion's (Q004);
  - a round-robin and FIBS ratings that put the variants on the ladder (Q005);
  - promotion of each variant that passes its PubEval gate into `models/<name>/` (Q006);
  - the best variants as new bots in the server's catalogue, beside the ladder (Q007);
  - a report page with the verdict (Q008).
- **Problem.** BG-87 proved that the expert inputs, a wider network and a second hidden layer learn, in 2,000-game smoke runs from one seed. Nothing says yet which of them is better after the champion's 300,000 games, by how much, or at what cost in speed.
- **Goals.** The comparison, with intervals, fair to the champion: the same seed, rates, lambda, round size and evaluation schedule, so that the width (`td-raw-160`), the inputs (`td-expert-80`), both (`td-expert-160`) and the inputs plus depth (`td-expert-deep`) are the only differences. Out of scope: replacing the champion (the owner's decision: this ticket reports whether a variant beats it), changing `.github/`, new code in the learner, the encoding or the gate.

## Success Criteria

- **S001-TRAINED**: four runs of 300,000 games from seed 1, each with a `curve.csv` of 16 points (0 to 300,000 every 20,000) of 400 duplicate-dice games against PubEval (AC 1).
- **S002-GATED**: each variant has a 10,000-game gate against the champion and one against PubEval, both kept as reports; a variant that fails the PubEval gate is not promoted (AC 2).
- **S003-PROMOTED**: every variant that passes is in `backend/ai/src/backgammon_ai/models/<name>/` with its gating report, and `champion/` is byte for byte as before (AC 3).
- **S004-SPEED**: decisions a second at 0 and 1 ply for the champion and each variant, from one script that is kept (AC 4).
- **S005-RATED**: the committed ratings report gains the variants' rows, from a seeded round-robin and FIBS ratings, with the ladder's order rules kept (AC 5).
- **S006-CATALOGUE**: the best variants are bots of the server's catalogue under new keys, tested, with their decision time written down; the existing `bot-td-*` do not change (AC 6).
- **S007-REPORT**: a page in the AI chapter gives the verdict: which change helped (the inputs, the width, the depth), by how much, with intervals, and what it costs in speed; the data are kept (AC 7).
- **S008-QUALITY**: `make check`, `make docs` and `pre-commit` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-CAMPAIGN**: run `backgammon-train` four times in the champion's way, in background chains that resume from checkpoints (Q001).
- **F002-MEASURES**: gates, speed script, round-robin, ratings and head-to-head comparisons between the variants (Q003 to Q005).
- **F003-CATALOGUE**: new `CatalogueEntry` values for the best variants, a seat that plays a named model, their availability check, their ratings, the tests of the catalogue (Q007).
- **F004-REPORT**: the page, its data under `.knowledge/03-ai/extras/td-variants-2026-12/` and the index entry (Q008).

**Non-Functional Requirements**

- **N001-CPU**: at most two training processes at once, each under `nice -n 19`, one BLAS thread each; no Docker, no browser, no LLM call; the machine is checked with `uptime` before each long stage.
- **N002-CHAMPION-UNCHANGED**: `champion/` is not touched; the existing bots, keys, ratings order and `bot-td-*` entries stay as they are.
- **N003-NO-COMMIT**: nothing is committed or pushed; `.github/` is untouched.
- **N004-REPRODUCIBLE**: every command, seed and date is recorded in the report; the same seed gives the same weights and the same games.

**Dependencies**

- **D001-BG-87**: the encodings, the shapes, the commands (`--encoding`, `--hidden-layers`, `--name`, `--champion FOLDER`) and the model names.
- **D002-BG-59-BG-63**: the round-robin and the ratings report; the server's catalogue and its tests.

**Edge Cases**

- **E001-STOPPED-RUN**: a chain stopped by the 2-hour limit of a single command resumes from the last checkpoint, exactly (BG-54); the chain stops itself cleanly before the limit.
- **E002-REPORT-ORDER**: promotion refuses a report that is not the candidate's newest, so the PubEval gate is played after the head-to-head one.
- **E003-FAILED-GATE**: a variant that does not pass is reported with its numbers and not promoted; the champion's gate being passed or not is the result, not a condition.
- **E004-RATED-BOTS**: an unpromoted model has no bot; a bot with no rating shows none.

**Out of Scope**

- Replacing the champion, more than 300,000 games, other seeds (a single seed is the protocol: the report says what that can and cannot show), 2-ply ratings, cube experiments, `.github/`, the frontend's design.

## Technical Approach

- **The champion's own recipe, one thing changed.** The command of `12-td-champion.md` with the flags of the shape: `--games 300000 --seed 1 --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400`, lambda 0.7, the rate 0.1 to 0.01 over 300,000 games, initial scale 0.1, rounds of 1, one process.
- **Segments.** One command may not run past about two hours, so a chain trains in segments of 20,000 games (`--games 20000`, `40000`, ... with `--planned-games 300000` every time) and stops itself before the limit; a new command continues from the checkpoint. A resumed run is exact, so the segments change no weight.
- **Order of the stages.** Trainings in two chains (the CPU limit), each chain gating its model when it finishes; the speed, ratings and docs after the trainings.

### Related ADRs

- `ADR-019` (BG-87): the variants, their names and the comparison rule; `ADR-013` (the learner), `ADR-011` (ratings).

### Code Quality Considerations

- PY400 (docstrings), Y415 (tests for the catalogue's new entries), Z300 (behaviour, not implementation), Y404 (no secrets, no cost), Z304.

## Detailed Component Design

- **C001-CHAINS**: two shell scripts in the session's scratch folder, each a chain of segments with a clock check; logs under `runs/logs/`.
- **C002-SPEED-SCRIPT**: `backend/ai/benchmarks/td_models_speed.py` (a benchmark like `search_benchmark.py`, typed and linted, never run by `make check`) plays every model's bots at 0 and 1 ply over a fixed seeded set of real positions, and times `choose_play` per decision, through the same `Policy` interface the server's pool calls.
- **C003-CATALOGUE**: a `ModelCheck` availability (the model's folder loads), a `ModelPolicy` (picklable settings that find the named model through the process cache, as `ChampionPolicy` does the champion), `variant_entries()` beside `ladder_entries()`, the composition root's wiring and the analysis commentary for the new bots.

## Testing Strategy

- **U001-CATALOGUE**: the entries' ids, names, keys and order; the ladder unchanged; ratings joined; availability when a model cannot load; the seat plays a legal move on a real position.
- **U002-ARENA**: each promoted model's arena bots play a short game (the registry's existing test, extended to the installed models).
- **K001-CHECKS**: `nice -n 10 make check`, `make docs`, `uv run pre-commit run --files ...`, after the trainings.

## Risk Assessment

- **R001-LENGTH**: about 4.5 hours of wall time with two chains. The curves and checkpoints are kept after each segment, so a stop loses at most a segment.
- **R002-ONE-SEED**: one seed per model cannot separate a real gain from a lucky run when the differences are small; the 10,000-game gates measure the networks as they are, not the training process (the report says so).
- **R003-SHARED-MACHINE**: speeds in games a second are lower bounds when the machine is busy.

## Open Questions

Every question is decided.

### Q001-THE-TRAININGS

**Decision:** the four runs, from seed 1, 300,000 games each, one process each:

```bash
uv run backgammon-train runs/raw-160 --games N --planned-games 300000 --seed 1 --hidden-layers 160 \
    --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400
uv run backgammon-train runs/expert-80 ...  --encoding expert-v1 --hidden-layers 80
uv run backgammon-train runs/expert-160 ... --encoding expert-v1 --hidden-layers 160
uv run backgammon-train runs/expert-deep ... --encoding expert-v1 --hidden-layers 128,64
```

with `N` 20,000, 40,000, ... 300,000 (one command each, resuming), under `nice -n 19` and `VECLIB_MAXIMUM_THREADS=1`. Two chains run at once: raw-160 then expert-deep, and expert-160 then expert-80, each model gated when its run ends.
**Rationale:** the champion's campaign (BG-55) used exactly these settings; with the seed, the rates, lambda, the round size and the evaluation schedule equal, the dice of every evaluation are the same, and the shape is the only variable.

### Q002-THE-CURVES

**Decision:** the curve of a run is its `curve.csv`: the network at 0 plies against PubEval in 400 duplicate-dice games from the run's seed, at 0 and every 20,000 games, as the champion's curve was recorded. The champion's own curve (in `12-td-champion.md`) is the reference. The gate takes the last checkpoint, chosen before any gate is played, not the best point of a curve.
**Rationale:** the same dice and the same interval make the five curves comparable point by point.

### Q003-THE-GATES

**Decision:** for each variant, in this order: `backgammon-gate RUN --opponent champion --seed 0`, then `backgammon-gate RUN --opponent pubeval --seed 0` (10,000 games, 5,000 duplicate-dice pairs, both at 0 plies, the arena's series; the PubEval gate is the newest report, which promotion demands). After the promotions, head-to-head gates between the variants (`--champion RUN`, seed 0) answer which change mattered: expert-80 against raw-160 (the inputs against the width), expert-160 against expert-80 (the width on top of the inputs), expert-deep against expert-80 (the depth on top of the inputs), expert-160 against raw-160 (the inputs on top of the width), in 10,000 games each.
**Rationale:** the gates' dice (seed 0) are not the curves' (seed 1); PubEval and the champion are fixed opponents; the pairwise gates isolate one change each.

### Q004-THE-SPEED

**Decision:** one script times `choose_play` of each model's bot at 0 and 1 ply over the same 300 decisions with dice, evenly spread over 12 seeded games of the champion's 0-ply bot against itself (the decisions with more than one legal play), in one process after one untimed pass, with `VECLIB_MAXIMUM_THREADS=1`: the median, mean and 95th percentile in milliseconds and decisions a second; the champion (`td-raw-80`) is the reference. The machine's load is in the output's header.
**Rationale:** the server's seats decide through `Policy.choose_play` in a pool worker; the same call in one process measures the model's cost without the pool's round trip.

### Q005-THE-RATINGS

**Decision (as run):** one seeded round-robin of the whole field, continued from the committed report: the ladder's six bots (Random, Heuristic, PubEval, Heuristic 1-ply, TD 0-ply, TD 1-ply) and the 0-ply and 1-ply bots of the four variants, 14 bots, 91 pairs, matches to 5 points with the cube, the Crawford rule and duplicate dice (BG-59's rules), **60 matches a pair** (BG-59 played 100: a reduction to fit two processes in about 40 minutes), seed 4. Each variant's PubEval column is 1,000 duplicate-dice money games, from seed 1 so that the ladder's six figures are the same games as before. `models/ratings.json` is regenerated by appending the run; BG-63's order test is kept.
**Rationale:** BG-59's design lets a later run continue from the report; a bot that does not play a run keeps a rating on an older scale, so the field must hold every bot whose rating is shown (a first plan with the ladder's four middle bots as anchors, and a first run without Random and Heuristic, both showed it: see Results).

### Q006-PROMOTION

**Decision:** `uv run backgammon-promote RUN --name NAME` for each variant whose PubEval gate is passed, never for the champion's folder; the weights (float32, about 65 to 150 KB each), the manifest and the gating report are committed in `models/NAME/`.
**Rationale:** the rule of BG-87's Q008: a variant ships on its gate against PubEval, whether it beats the champion is the result.

### Q007-THE-CATALOGUE

**Decision:** two variants, each at 0 and 1 ply, are added as four bots after the ladder's seven and before Claude's, with ids `bot-td-expert-80-0ply`, `bot-td-expert-deep-0ply`, `bot-td-expert-80-1ply` and `bot-td-expert-deep-1ply` and display names such as "TD Expert 80, 1-ply"; the entries use the report's ratings under the arena's names. The ladder's order, ids, entries and `bot-td-*` stay. They are listed by depth and then by cost, and their ratings do not reorder them (a rating run of this size does not separate the 0-ply and 1-ply bots of a network). The variants chosen are the cheapest of the three level expert networks and the one with the highest points a game against PubEval; they say no numbers after a play, since the commentary is the champion network's.
**Rationale:** the ladder is the measured order of the original bots; new bots are beside it, and the test that compares the report with the fixed order keeps guarding it.

### Q008-THE-REPORT

**Decision:** a new page, `20-td-variants-results.md`, with the index updated, and the data under `.knowledge/03-ai/extras/td-variants-2026-12/`: the four `curve.csv`, the gating reports, the speed table, the round-robin's log summary and the ratings. The page has the curve table (and a Mermaid chart if the docs build supports it), the gates with intervals, the head-to-head results, the speed, the ratings and the verdict. `19-td-variants.md` links to it.
**Rationale:** BG-87's page is the reference for the machinery; the results are a report that can stand on its own.

## Results

- **Trainings:** four runs of 300,000 games from seed 1, in two chains of resumable segments of 20,000 games, 1.5 to 3.1 hours each (the report has the table). A resumed `backgammon-train` that is given only `--games` evaluates every 1,000 games on 200 games: the first segments of `raw-160` and `expert-160` ran so before the chains were restarted with every option; no weight is affected, and the stray points are kept in their own files.
- **Gates:** all four pass against PubEval (+0.389, +0.452, +0.445, +0.460); against the champion, `raw-160` is level (-0.020, interval -0.045 to +0.005) and the three expert networks win (+0.114, +0.076, +0.093). Head to head: the inputs +0.107 to +0.114, the width -0.020 and -0.011, the second layer +0.011 and +0.015 (not significant).
- **Promoted:** all four, into `models/<name>/`; `champion/` unchanged.
- **Speed:** `backend/ai/benchmarks/td_models_speed.py` (a new benchmark): 0.05 to 0.07 ms a decision for the raw bots and 0.21 to 0.26 ms for the expert ones at 0 plies; 6.9 to 10.3 ms and 10.6 to 15.6 ms at 1 ply.
- **Ratings:** a first plan (the variants against four anchors, 100 matches a pair, 12 bots) rated the variants but left Random and Heuristic on the old scale; a 14-bot run at 100 matches a pair was stopped by the two-hour limit of a single command before it wrote its log. The committed report is the 14-bot run at 60 matches a pair; the ladder's six ratings fell by 200 to 300 points with their order kept (the report explains why).
- **Catalogue:** four bots added (rungs 8 to 11), `ModelPolicy` and `warm_models` in `backgammon_ai.td`, `ModelCheck`, `VariantBot`, `variant_entries` and `built_in_entries` in the server's catalogue; the composition root seeds, seats and warms them; tests for each.
- **Report:** `.knowledge/03-ai/20-td-variants-results.md`; data in `.knowledge/03-ai/extras/td-variants-2026-12/`.
