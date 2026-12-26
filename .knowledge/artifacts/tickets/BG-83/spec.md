# Spec: Recorded tournament of the LLM models and the TD network, and the comparison report

**File:** `.knowledge/artifacts/tickets/BG-83/spec.md`
**Task ID:** BG-83
**Created:** 2026-12-25
**Status:** Implemented (the GPT models wait for OpenAI credit)

---

## Overview

- **Summary.** Play a recorded tournament of the Claude models against the TD-Gammon bots and each other, and report which play backgammon better. The games are single money games without the cube, in duplicate pairs, played through the arena of BG-82 and recorded; the report is made from the records alone by a new command, `backgammon-arena llm-report`, which also replays every recorded decision with the engine and asks the TD champion how much equity each play gave away. The report page is `.knowledge/03-ai/17-llm-tournament.md`; the records, the logs and the figures are committed beside it under `.knowledge/03-ai/extras/llm-tournament-2026-12/`.
- **Problem.** The owner wants to know which models play better: the Claude models, the GPT models and the TD network, compared with each other. BG-82 built the means (a bot per model, recording, a price table, a spend guard) and played two smoke games. Three things were missing: a way to play many games at once (the series command plays one game after another, and a round-robin played matches only, whose prompt tells a model that gammons do not count in a 1-point match), a way to read the records, and a way to measure the quality of a play, since LLM games are few and win rates need hundreds of them.
- **Owner's rules (2026-12-25).**
  - Keys sit in a git-ignored `.env`, passed only with `--env-file`; never read, printed or logged.
  - Real games are allowed if every game is recorded. One shared cap of 100 euros a day, which the arena reads as 100 dollars. **This tournament's budget is 90 dollars in all**, counting what the ledger already held; one arena process at a time, as the ledger is not locked across processes.
  - OpenAI had no credit in BG-82's smoke test: one tiny recorded check first, and the GPT models stay out of the run if every call is still refused.
  - Docker is off and the CPU stays modest; no `rm`, `kill`, `chmod` or `docker`; ports 8000 and 3000 stay untouched.
- **Goals.** A committed, replayable record of the games; a report that ranks the models with honest intervals, from cost and latency to the quality of each play, and that can be made again when games are added, GPT included.

## Success Criteria

- **S001-RECORDS**: every game of the tournament is recorded as gzipped JSON Lines parts under 400 KB, committed with the tournament's logs and the report's figures, and each replays with the engine to its recorded result.
- **S002-REPORT-COMMAND**: `backgammon-arena llm-report PATH...` reads records and prints, as Markdown: points per game with 95% intervals, head-to-head records, each model's points per game against the benchmarks, cost and latency, and move quality; `--results` writes the figures as JSON and `--ratings-log` writes a log that `backgammon-arena ratings` rates.
- **S003-MOVE-QUALITY**: for each decision with a choice, the judge values every legal play with the TD champion at 1 ply and records the equity the play made lost against the best; the report gives each bot's mean equity lost in millipoints, its blunder rate (over 0.08), the share of plays equal to the judge's, and its fallback rate, with the TD bots' own figures as references.
- **S004-PAGE**: `17-llm-tournament.md` states the method, the tables, findings with how sure they are, the caveats, annotated examples and the exact commands to reproduce or extend the run, and is listed in the chapter index.
- **S005-BUDGET**: the tournament's spend never passes 90 dollars; the report states what it cost, its prices and the day they were read.
- **S006-GPT-PENDING**: the report says the GPT models are pending OpenAI credit, with the commands to add them ready.
- **S007-QUALITY-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`; the AI package at 100% line and branch coverage; no test reaches a network.

## Requirements Analysis

**Functional Requirements**

- **F001-MONEY-ROUND-ROBIN**: `backgammon-arena roundrobin A B... --money --games N` plays N single money games for each pair instead of matches. A unit is one game, or with `--duplicate` two games with the same dice and the sides swapped; units run on the round-robin's threads (LLM bots) or processes (policy bots), are recorded per pair and guarded by the ledger, exactly as matches are. `MatchSeries` accepts money settings (each match is then one game); the report's words and its points per game follow (Q001).
- **F002-JUDGE**: `arena/llm_judge.py` replays a recorded game with `walk_session` and, for each `play` step with a choice, values every legal play with an evaluator searched `plies` deep (the root is never filtered), and returns the equity lost by the play made, the judge's best play and its value. A `JudgementCache` keeps the valuations in a gzipped file by game and step, for one judge and depth (Q003, Q004).
- **F003-REPORT**: `arena/llm_report.py` reads records into `Game`s and sums them up: `bot_results`, `pair_results`, `cost_results`, `quality_results`, `rating_log`, `build_report`, `format_markdown`, `report_json` (Q002, Q005).
- **F004-REPORT-COMMAND**: `arena/llm_report_cli.py`, reached as `backgammon-arena llm-report`; options `--results`, `--judgments`, `--plies`, `--top-k`, `--sample`, `--no-judge`, `--examples`, `--ratings-log`.
- **F005-RECORD-READING**: `CallRecord.from_json` reads a call back; `walk_session` yields each step of a record with the match as it stood before it.
- **F006-LEDGER-SAFETY**: the ledger saves its spend from many threads without losing a dollar (Q006); a record file is readable up to the last finished game even if the run dies (Q007).
- **F007-TOURNAMENT**: the games of the run, sized by measured cost (Q008); the GPT check first (Q009).

**Non-Functional Requirements**

- **N001-NO-NETWORK-IN-TESTS**: the report and the judge are tested on records of policy bots with calls attached by hand, and on a heuristic evaluator; the champion is used in one test only.
- **N002-NO-SECRETS**: the records hold no key; the report reads records, never `.env`.
- **N003-COVERAGE**: the AI package at 100% line and branch coverage.
- **N004-CPU**: the judge is one process; at 1 ply it takes about 25 ms a decision with the champion.

**Edge Cases**

- **E001-STOPPED-GAME**: a game the spend guard stopped (`complete: false`) is in the cost totals but in no result and no judgement.
- **E002-FALLBACK**: a decision the fallback bot played is counted, not judged: the model did not choose it.
- **E003-PAIR-IN-TWO-FILES**: a pair met in several record folders is one pair; the first-named bot of its first file is its first.
- **E004-ONE-UNIT**: a result over fewer than two independent units has no interval and says so.
- **E005-NO-JUDGE**: `--no-judge` replays nothing and loads no network.
- **E006-MATCH-RECORDS**: a record of matches is refused by the report, which reads money games.

**Out of Scope**

- The GPT games (no credit); cube play and resignation by models (ADR-014); matches with the cube beyond a few for flavour; a judge deeper than 2 plies; a rollout judge or GNU Backgammon.

## Technical Approach

### Decisions

- **Q001-MONEY-GAMES-NOT-MATCHES**: the tournament plays single money games without the cube. A 1-point match through the existing round-robin would have given parallel games and a rateable log, but its prompt tells the model "match to 1 point", where gammons do not count, while the judge and the TD bots value gammons: the models would be asked to play another game than the one they are judged on. So the round-robin gained `--money` (F001) and the ratings log is made from the records (Q005).
- **Q002-INTERVALS**: points per game are over the independent units, which are the pairs of games that duplicate dice make (the arena's rule), and the move-quality mean is over games, since the decisions of one game are not independent: the mean is a ratio, and its variance is the residuals of the games around it (the cluster-robust estimate). A win rate has a Wilson interval over games.
- **Q003-THE-JUDGE**: the TD champion (committed, +0.387 points a game against PubEval) at 1 ply, which weighs the opponent's 21 rolls and best replies. Every legal play is valued (no top-k filter at the root), because an LLM's blunders are often plays the 0-ply values would have filtered out. Equity is the cubeless money equity in points per game; its loss is reported in millipoints, as GNU Backgammon does. A blunder is a play that gives away more than 0.08; a play "equals the judge's" when it is worth the best play's value (transpositions are equal). 2 plies, with a filter of 4 below the root, cost about 2.4 s a decision, so they judge a sample (`--sample`), as a check on the 1-ply judge.
- **Q004-CACHE**: the search is the long part of a report, so the valuations are cached by game and step in a gzipped file for one judge and depth; a later report with more games searches only what is new. The cache is committed with the figures, so the report on the committed records is quick to reproduce.
- **Q005-RATINGS-LOG**: `ratings` rates matches to n points, and a money game has no length. The report writes each complete game as a 1-point match won by whoever won the game, in file order, which `backgammon-arena ratings LOG --pubeval-games 0 --out FILE` rates by the FIBS formula; `models/ratings.json` is never touched. Gammons are not in a FIBS rating; points per game carry them.
- **Q006-LEDGER-RACE**: the first threaded run of money games found a race in BG-82's ledger: two threads saving at once read the daily file, added and replaced it through one temp file, so one could lose its share or fail. Saves are now serialised, with a test that fails without it.
- **Q007-SYNC-FLUSH**: a record file's gzip stream ended only when the run closed it, so a run that died lost up to 400 KB of finished games. The writer now flushes the stream after each session.
- **Q008-SIZES-BY-MEASURED-COST**: the field and the sizes are in the tournament section of the page. Per side-game, Haiku measured 0.0135 dollars, Sonnet 0.16 and Opus 0.43, against BG-82's estimates of 0.013, 0.25 and 0.5; the sizes follow: many games for cheap models, few for dear ones, the benchmarks of the TD network and PubEval for every model, the head to head of the models with fewer, and `random` as a sanity check. `claude-fable-5-2` is included only with the sample the remaining budget allows.
- **Q009-GPT-OUT**: the one tiny check (`gpt-6-luna` against `random`, under 0.5 dollars, recorded in the scratch folder) got `credit_balance_exhausted` on every call and played as the fallback, so no GPT game is in the tournament. The commands to add them are in the page.

### Integration points

New: `arena/llm_judge.py`, `arena/llm_report.py`, `arena/llm_report_cli.py`. Changed: `arena/matches.py` (money settings), `arena/roundrobin.py` and `roundrobin_cli.py` (`--money`), `arena/recording.py` (`CallRecord.from_json`, `walk_session`, sync flush), `arena/spend.py` (serialised saves), `arena/registry.py` and `cli.py` (the `llm-report` command), the arena's `__init__`.

## Test Strategy

- **Unit**: the judge on games of policy bots (a bot that plays the judge's choice gives away nothing, a random one does), forced decisions skipped, fallbacks and comments read from the calls, the cache's round trip and refusals, the report's arithmetic on hand-built games (points per game and their units, pairs met twice, costs and latencies, stopped games, move quality and its cluster interval, the ratings log read back by the ratings), the Markdown and JSON, and the command's usage errors.
- **Integration**: a money round-robin with a fake LLM bot, recorded and replayed to the final position; the ledger from many threads; the command through the arena's `main`.
- **Manual**: the tournament itself, with the owner's keys, under the cap.

## Risks

- **R001-SMALL-SAMPLES**: a few dozen games per pairing leave wide intervals on points per game; the report says which comparisons it cannot separate and leans on move quality, which has hundreds of decisions per model.
- **R002-ONE-JUDGE**: the judge is a 1-ply network, strong but not perfect, and cubeless; it prefers its own style, and a play it dislikes may be fine. The 2-ply sample and the TD bots' own figures bound this.
- **R003-MODEL-DRIFT**: models change under their names; the report prints the date and the prices it used, and the records name the model that answered.
- **R004-OVERSHOOT**: calls in flight when the cap is reached (12 threads, at most a few tenths of a dollar for Opus).

## Results

- **Played, 2026-12-25 and 26**: 1,072 recorded money games, in duplicate pairs: 472 with a Claude model on at least one side (Haiku 276, Sonnet 132, Opus 84, Fable 24, `random` 12 sanity games; the models against `td-1ply`, `pubeval` and a little `td-0ply`, and against each other) and 600 between the benchmarks; 13,687 LLM calls, **84.56 dollars** of the 90 (0.013, 0.16, 0.47 and 0.85 dollars a game for a side of Haiku, Sonnet, Opus and Fable), in 4.5 hours of play. GPT: out (Q009).
- **Headline** (the page has the tables and the confidence): `td-1ply` and `td-0ply` beat every Claude model, with every interval below zero; `pubeval` beats Haiku and Sonnet, and Opus and Fable cannot be separated from it. Against `td-1ply` and `pubeval` pooled: Opus -0.57 points a game, Fable -0.67 (24 games), Haiku -1.18, Sonnet -1.49. The plays agree: mean equity given away per play 61 mp for Opus, 47 for Fable (642 plays), 69 for Haiku, 83 for Sonnet, against 27 for PubEval, 8 for `td-0ply` and 164 for a random player; the largest mistakes are hits (55% of the plays that gave away over half a point, against 27% of all plays).
- **Found on the way** (Q006, Q007): the ledger's race between threads, and the record's gzip stream, which a run that died would have left unreadable. A cosmetic fault of BG-82's per-unit event loops (`Event loop is closed` printed at the end of 15 units) is noted in the page, not fixed.
- **Tests**: the AI package at 100% line and branch coverage; the backend suite and `make check` green (the PostgreSQL tests skip without Docker).
