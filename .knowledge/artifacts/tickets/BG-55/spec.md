# Spec: Gating and the first champion

**File:** `.knowledge/artifacts/tickets/BG-55/spec.md`
**Task ID:** BG-55
**Created:** 2026-12-25
**Author:** Hayoun-Gabriel
**Status:** Implemented

---

## Overview

- **Summary.** Make "only stronger networks ship" a rule the tools enforce (FR-305, US-33), then ship the first network (UAT-23):
  - **a gate**, `backgammon-gate`, that plays a candidate against the reigning champion, or against PubEval when there is none, over 10,000 duplicate-dice games at 0 plies and writes a gating report (Q001 to Q006);
  - **a promotion**, `backgammon-promote`, that copies a candidate into the champion's folder only with a report that passed, belongs to that candidate and is the newest for it (Q007);
  - **manifest format 2**, which carries the gating summary, and a loader that reads formats 1 and 2 (Q008);
  - **the first champion**, trained by BG-54's learner on the owner's machine, gated against PubEval and committed with its report under `backend/ai/src/backgammon_ai/models/champion/` (Q009, Q011, Q012).
- **Problem.** BG-56 puts a TD bot on the ladder and needs a committed network that has been shown to be stronger than a benchmark, not merely trained. Without a rule enforced by tools, any file could ride on a gate that was run for another one.
- **Goals.** A verdict that cannot be tied to the wrong weights; the same seed gives the same result, so the arena reproduces it; a champion of about 65 KB that loads in one call; no new package.

## Success Criteria

- **S001-GATE**: `backgammon-gate CANDIDATE` plays the candidate against the champion (or PubEval when none exists, or when asked), both at 0 plies, over 10,000 games in duplicate-dice pairs, seeded; the report states the points per game with the 95% interval over the 5,000 pairs, the win rate with its interval, the gammon and backgammon counts, the seed, the games, the code's commit and the time taken (AC 1).
- **S002-VERDICT**: the gate passes only when the lower end of the points-per-game interval is above zero (BG-47's rule); the report records the verdict, and a failed gate exits with status 1 and says so (AC 2).
- **S003-PROMOTION**: `backgammon-promote CANDIDATE` copies the candidate into the champion's folder only with a report that passed, names the SHA-256 of the weights it will write, and is the newest for the candidate; it writes the report's summary into `manifest.json`; a failed, a foreign, a stale and a too short report are each refused with a message of its own (AC 3).
- **S004-FORMAT-2**: a manifest of format 2 holds the gating summary; the loader reads formats 1 and 2, refuses any other version, and a model with no gating is still written as format 1 (BG-53 note).
- **S005-CHAMPION**: the first champion, `weights.npz` (65,638 bytes, float32) and `manifest.json`, with `gating-report.json`, is committed under `backend/ai/src/backgammon_ai/models/champion/` and loads with `load_champion()` (AC 4).
- **S006-UAT-23**: the committed report shows the champion beating PubEval with 95% confidence over 10,000 duplicate-dice games, and the command that gave it is recorded (AC 5).
- **S007-CHAMPION-TEST**: a test loads the committed champion, checks its hash against the manifest and the report, and that it beats the Random bot over 200 games; no test trains or gates a full run (AC 6).
- **S008-STOP-RULE**: had the campaign not beaten PubEval, the ticket would have stopped with the curve and the settings recorded (AC 7); it did beat it: +0.387 points a game, interval +0.361 to +0.412 (Q012).
- **S009-QUALITY**: `make check` and `make docs` pass; the packages touched are at 100% line and branch coverage; the training page, the network page, the bot ladder, a champion page and `architecture.md` follow.

## Requirements Analysis

**Functional Requirements**

- **F001-FORMAT-2** (`backgammon_ai.td.model`): `GatingSummary`, `Model.gating`, `weights_digest(model)`, `stored_network(model)`; `save_model` writes format 2 when the model has a gating summary, else format 1; `load_model` reads both (Q002, Q008).
- **F002-CHAMPION** (`backgammon_ai.td.champion`): `CHAMPION_FOLDER`, `REPORT_FILE`, `load_champion()` (Q009).
- **F003-REPORT** (`backgammon_training.gating_report`): `Contender`, `GatingReport`, `report_json`, `parse_report`, `read_report`, `write_report`, `report_path`, `report_numbers`, `next_number`; strict, like the model's manifest (Q006).
- **F004-GATE** (`gating.py`, and `evaluation.py`'s new `evaluate_against_network`): `passes(summary)`, `run_gate(...)`, `format_gate(report)`, `current_commit()` (Q001 to Q006).
- **F005-PROMOTION** (`promotion.py`): `check_promotion(...)` and `promote(candidate, champion, report=)` (Q007, Q010).
- **F006-COMMANDS** (`gating_cli.py`): `backgammon-gate` and `backgammon-promote`; exit status 0, 1 or 2 (Q001, Q003).
- **F007-ERRORS** (`errors.py`): `GatingReportError`, and `PromotionError` with `FailedGateError`, `ForeignReportError`, `StaleReportError`, `ShortGateError`.

**Non-Functional Requirements**

- **N001-DETERMINISM**: the same candidate, opponent, games and seed give the same points, interval and counts to the bit; only the time and the date differ between two reports (Q005).
- **N002-NO-RIDER**: a report is tied to the weights file that will be written, not to a folder or a name: promotion recomputes that file's SHA-256 (Q002).
- **N003-SIZE**: the committed model is under the pre-commit hook's 500 KB.
- **N004-QUALITY**: mypy `--strict`, ruff, import-linter, deptry; reST docstrings; 100% coverage of both packages; no test plays more than a few dozen games, but the champion's 200 against Random.

**Dependencies**

- **D001-BG-53**: the model files and the loader, which gain format 2.
- **D002-BG-54**: the learner's run folder, which is the candidate, and `evaluate_against_pubeval`'s way of playing a series.
- **D003-BG-31-BG-33-BG-47**: the arena's duplicate series and intervals, PubEval, and the rule that the lower end of the interval must clear zero.
- **D004-DOWNSTREAM**: BG-56 loads the champion with `load_champion()`; BG-64 reads its probabilities.

**Edge Cases**

- **E001-NO-CHAMPION-YET**: with no champion folder the gate's opponent is PubEval, and promotion accepts only a PubEval report.
- **E002-PUBEVAL-ON-REQUEST**: gating against PubEval while a champion reigns is allowed and informative, but promotion refuses it as stale.
- **E003-CANDIDATE-CHANGED**: a run that goes on training after its gate has other weights; the old report is foreign.
- **E004-FLOAT64-CANDIDATE**: a run's float64 checkpoint is gated as it will ship, rounded to float32 (Q002).
- **E005-TOO-FEW-GAMES**: the gate accepts any even number of games, 4 or more, so that tests can run a few; promotion refuses a report of fewer than 10,000 (Q007).
- **E006-REPORT-EDITED**: a report whose `passed` disagrees with its interval is refused as malformed; promotion recomputes the verdict from the numbers.
- **E007-GIT-ABSENT**: with no git or no repository the commit is `unknown`.

**Out of Scope**

- The TD bots and the arena's registration of the champion (BG-56); the cube strategy (BG-58); changing `.github/` or the nightly run, which would need the owner's OK (the gate is too long for CI).

## Technical Approach

- **The arena plays the gate.** The gate is the arena's duplicate series between two seats, as the learning curve is, so `backgammon-arena` reproduces its games once BG-56 registers the champion (Q004).
- **Two commands, one report.** Deciding and shipping are different acts: the gate measures and records; promotion trusts nothing but the record, and checks it against the files in front of it.
- **Test first (Y415).** Format 2's tests change the loader's existing ones; the gate and promotion are tested on seeded models of 4 hidden units, a few games, and on reports written by hand.

### Related ADRs

- `ADR-013`: decision 5 says a new field, "such as the gate's summary (BG-55)", gets a new format version that the loader reads beside the old one; decision 6 says the campaign records what it used in the provenance. No new ADR: the choices below carry them out.
- `ADR-002`: the gate and promotion live in `backgammon_training`, which no package imports; the loader and the champion's folder live in `backgammon_ai.td`, which the server's image carries.

### Code Quality Considerations

- PY301 (frozen values: summary, report, contenders), PY302 (pure functions: the verdict, the report's JSON), PY500 and PY507 (one hierarchy, an error for each refusal), PY109 (no `Any`), Y413 (doctests), Z304 (edge cases above), Z309, Z400 (named constants).

## Detailed Component Design

- **C001-GATING-SUMMARY**: `GatingSummary(opponent, opponent_sha256, games, seed, points_per_game, points_low, points_high, win_rate, gammons, backgammons, commit)`, frozen. `opponent` is `pubeval` or `champion`; `opponent_sha256` names the champion's weights and is `None` for PubEval. `gammons` and `backgammons` are the candidate's wins by those levels. The manifest's `gating` object has these fields, in this order.
- **C002-MANIFEST-2**: format 1 has the seven fields of BG-53; format 2 has them and `gating` after `provenance`. The loader checks the version first (1 or 2, else `ModelVersionError`), then the fields of that version: a `gating` in format 1 is an extra field, and format 2 without one is a missing field.
- **C003-DIGEST**: `stored_network(model)` is the network as its file holds it (rounded to the dtype, in float64); `weights_digest(model)` is the SHA-256 of the file `save_model` would write, without writing it. The gate plays `stored_network` of the float32 model and reports `weights_digest`; promotion recomputes both.
- **C004-REPORT**: `GatingReport(number, opponent_kind, games, seed, points_per_game, points_low, points_high, win_rate, win_low, win_high, candidate, opponent, commit, seconds, finished)`; `Contender(name, sha256, wins, gammons, backgammons, points)`. `passed` is a property: `points_low > 0`. The JSON is `format` `backgammon-gating-report`, version 1, with `candidate` and `opponent` objects, the `units` (the pairs) and `passed`; two-space indents, a final newline.
- **C005-GATE**: `evaluate_against_pubeval` and `evaluate_against_network` build `Series(games, seed, duplicate=True)`, the candidate's seat first, `SearchPolicy(TDEvaluator(network), plies=0)` for the candidate and the champion, `PubEvalPolicy()` for PubEval, play it with the arena's `play_series` and sum it up with `summarize`. `run_gate` loads the candidate, rounds it to float32, chooses the opponent, plays, builds the report, numbers it and writes it into `CANDIDATE/gating/gate-NNNN.json`.
- **C006-PROMOTE**: `check_promotion` reads, in this order: the report's candidate hash against the one the candidate would ship with (`ForeignReportError`); the verdict (`FailedGateError`); the games (`ShortGateError`); a newer report in the candidate's `gating` folder, or an opponent that is not the reigning champion (`StaleReportError`). `promote` then builds the format 2 model, writes the champion's three files through a scratch folder, and returns the model.
- **C007-COMMANDS**: `backgammon-gate CANDIDATE [--opponent auto|pubeval|champion] [--games 10000] [--seed 0] [--champion FOLDER]`; `backgammon-promote CANDIDATE [--report FILE] [--champion FOLDER]`. The default champion folder is `CHAMPION_FOLDER`.

## Testing Strategy

- **U001-FORMAT-2** (`test_td_gating_format.py`, and `test_td_model.py` for the version check): the manifest of a gated model, the round trip of the summary, a format 1 model still written as before, format 1 and 2 both read, version 3 and 0 refused, a `gating` field refused in format 1 and required in format 2, malformed summaries refused, the digest equals what `save_model` returns, the stored network equals the loaded one.
- **U002-CHAMPION-FILES** (`test_td_champion.py`): the committed champion loads, its hash agrees with its manifest and its report, its size is under the hook's limit, it beats Random in 200 games.
- **U003-REPORT** (`test_gating_report.py`): the JSON of a report, its round trip, every refusal of a malformed report, the numbering of a folder's reports; `test_evaluation.py` for the games against a network.
- **U004-GATE** (`test_gating.py`): the verdict from intervals just above, at and below zero and with no interval; a gate of a few games, end to end, on seeded models (the verdict is not asserted, the report's shape is); the same seed twice gives the same numbers; the opponent chosen when a champion exists and when it does not; the report's commit and time.
- **U005-PROMOTION** (`test_promotion.py`): a promotion on a report written by hand, the champion folder it writes and its manifest; each refusal with its own message and nothing written; a float64 candidate promoted as float32.
- **U006-COMMANDS** (`test_gating_cli.py`): both commands through `main` with scripted streams: a pass, a failed gate with exit 1, usage errors, the refusals.
- **M001-MANUAL**: the campaign, the gate and the promotion on the owner's machine, with their command lines, seeds and times, in the champion page. Done: the campaign ran 300,000 games in 54 minutes (94.7 games a second); the gate over 10,000 duplicate-dice games took 107.4 seconds and gave +0.3866 points a game, interval +0.3609 to +0.4123, 6,237 wins (62.4%), 1,932 gammons and 200 backgammons; the same games through the arena's interface, from the committed champion, gave the same numbers to the last digit (109.7 seconds).

## Risk Assessment

- **R001-NO-CONVERGENCE** (Risk 3): the campaign ran before the gate was built, and the curve showed it ahead of PubEval from 20,000 games on (Q012); the gate is the proof over 10,000 games.
- **R002-SELECTION**: a checkpoint picked for its curve point would be a lucky one. The gate takes the run's last checkpoint, chosen before any gate; its dice (seed 0) are not the curve's (seed 1) (Q005).
- **R003-FLOAT32**: rounding the weights could change play. The gate plays the rounded network, so the verdict is the shipped file's (Q002).
- **R004-DIRTY-TREE**: the commit the report records is the checkout's HEAD, with `-dirty` when the tree has uncommitted changes, as it had while this ticket was built; the report's numbers do not depend on it (Q006).

## Open Questions

Every question is decided; the decisions are recorded for BG-56.

### Q001-TWO-COMMANDS

`backgammon-gate` and `backgammon-promote`, both in `backgammon_training` (`gating_cli.py`): the gate needs the arena and the promotion the gate's report, and nothing outside the training package may import the arena. The ticket asks for the two as separate acts. The exit status is 0 when the gate passed or the promotion was made, 1 when the gate failed or the promotion was refused, 2 for a usage error or files that cannot be used.

### Q002-CANDIDATE-AS-SHIPPED

A candidate is a model folder of either dtype, usually the run's float64 checkpoint. A champion is float32, and rounding changes weights by about 1e-8, which can change a play. The gate therefore plays `stored_network` of the model as a float32 one, and the report's candidate hash is `weights_digest` of that: the SHA-256 of the `weights.npz` promotion will write. Promotion recomputes it from the candidate folder; a different one means the folder is not what was gated. For a candidate already in float32 the hash is the file's own.

### Q003-VERDICT

The gate passes when `points_low > 0`, the lower end of the arena's 95% interval over the pairs (normal approximation, BG-47's rule): the points of the pairs are the independent units, 5,000 for 10,000 games. This is strict: an interval ending at exactly 0 fails. The rule is two-sided at 95%, so its false-promotion rate against an equal opponent is about 2.5%. Promotion recomputes the verdict from the report's numbers and refuses a report whose `passed` disagrees (E006).

### Q004-OPPONENT-AND-ARENA

`--opponent auto` (the default) is the champion when its folder holds one, else PubEval; `pubeval` and `champion` force one (`champion` with none is an error). Both sides play at 0 plies, as the TD bots will (Q006 of BG-54). The candidate is the arena's first seat, White in even games, and the series is `Series(games, seed, duplicate=True)`, so `backgammon-arena td-0ply pubeval --games 10000 --duplicate --seed S` plays the same games once BG-56 registers the champion as `td-0ply`: BG-56's acceptance criterion re-runs it and agrees with the report to the last digit.

### Q005-SEED

`--seed` defaults to 0. The learning curve is measured on the run's seed (1 for the first campaign), so the gate's dice are not the ones the checkpoint was watched on, and the checkpoint is the run's last, not the best of its curve. The gate's 10,000 games take about 5 minutes (25.7 ms a game, BG-54 Q007), one process.

### Q006-REPORT

JSON, `backgammon-gating-report` version 1, one file for each gate, `gate-0001.json` and so on, in `CANDIDATE/gating/`: the number is one more than the highest in that folder. It holds what AC 1 lists, the units, the verdict, `finished` (UTC, to the second) and `seconds` (the gate's own time, from `time.perf_counter`). `commit` is `git describe --always --dirty --abbrev=40` of the checkout, `unknown` without git or a repository. The reader is as strict as the model's: exact fields, types, finite numbers, a lower end not above the mean, a hash of 64 hexadecimal digits.

### Q007-PROMOTION-REFUSALS

Four refusals, each a `PromotionError` with its own message, in this order (the first that applies): **foreign** (the report's candidate hash is not the one the candidate would ship with), **failed** (its lower end is not above zero), **too short** (fewer than 10,000 games: the gate is the rule, a four-game run is not), **stale** (the candidate's `gating` folder holds a newer report, or the report's opponent is not the one that reigns: the champion whose hash it names, or PubEval when none reigns). Nothing is written by a refusal. The ticket names three; the fourth closes the way round it that `--games 4` would open.

### Q008-FORMAT-2

Format 2 adds one field, `gating`, to format 1's seven. A model written without gating stays format 1 (BG-54's checkpoints, and every test fixture, are unchanged byte for byte); a model with it is written as format 2. The loader reads both, checks the version before anything else, and refuses a `gating` in format 1 as extra and format 2 without it as missing. `GatingSummary` validates its fields: a known opponent, a hash exactly when the opponent is the champion, an even number of games of 2 or more, finite numbers, win rate in 0 to 1, an interval around the mean. It does not require a pass: the loader reads models, the gate decides.

### Q009-CHAMPION-FOLDER

`backend/ai/src/backgammon_ai/models/champion/`, in the package so that the server's image carries it: `weights.npz`, `manifest.json` (format 2) and `gating-report.json` (the report that promoted it). `backgammon_ai.td.CHAMPION_FOLDER` is the folder next to the package's code, and `load_champion()` loads it with the loader's checks. A later champion replaces the three files; the repository's history is the history of champions (the ticket's note). The report's `candidate.weights_sha256` and the manifest's `weights_sha256` are the same, and a test checks it.

### Q010-WRITING-THE-CHAMPION

Promotion writes the three files into a scratch folder next to the champion's, then moves them over the old ones: the weights first, the report, the manifest last, so that a failure leaves either the old champion or a folder whose manifest is refused by the loader, never a manifest that vouches for other weights.

### Q011-THE-CAMPAIGN

BG-54's recipe, unchanged, on the owner's machine: `backgammon-train <run> --games 300000 --seed 1 --checkpoint-every 10000 --evaluate-every 20000 --evaluation-games 400`, 80 hidden units, lambda 0.7, the rate from 0.1 to 0.01 over the 300,000 games, one process, about 95 games a second (53 minutes). The budget of the ticket's stop rule was 300,000 games and about an hour.

### Q012-THE-CURVE

The curve against PubEval over 400 duplicate games, every 20,000 games, is in the champion page: from -2.37 points a game at the start to +0.245 at 20,000, between +0.11 and +0.40 until 280,000 games, and +0.458 at 300,000 (interval +0.326 to +0.589). The campaign never needed tuning, so the stop rule of Risk 3 did not apply.

### Q013-SHARED-FILES

`backend/training/pyproject.toml` (the two scripts), `AGENTS.md` (the quick reference and the tree), `architecture.md`, the AI chapter (`03-bot-ladder.md`, `09-td-network.md`, `11-td-training.md`, a new `12-td-champion.md` and the index), `.knowledge/index.md`, `backend/ai/README.md` and `backend/training/README.md`. `.github/` is untouched; the root `pyproject.toml`, the Makefile and the Dockerfile needed no change (the package's wheel carries `models/champion/`, checked with `uv build`).
