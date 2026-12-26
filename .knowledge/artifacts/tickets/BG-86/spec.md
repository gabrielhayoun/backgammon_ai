# Spec: Strategy knowledge for the LLM players through retrieval, and a recorded experiment against TD-Gammon

**File:** `.knowledge/artifacts/tickets/BG-86/spec.md`
**Task ID:** BG-86
**Created:** 2026-12-26
**Status:** Implemented

---

## Overview

- **Summary.** Give the Claude models backgammon strategy to read, and measure whether it helps them. The knowledge is a small corpus of original strategy notes written for this project, in Markdown, split into short titled sections. A retriever, pure Python, describes the position on roll and ranks the sections with BM25; an option on the LLM agent and on the arena's LLM bots (`--strategy none|rag|primer`) puts the best sections into the decision's user message (`rag`) or the whole corpus into the cached system prompt (`primer`). The experiment plays recorded games against `td-1ply` on the same dice as BG-83's baseline and compares them with it. The page is `.knowledge/03-ai/18-llm-strategy.md`; the records and the reports are committed under `.knowledge/03-ai/extras/llm-strategy-2026-12/`.
- **Problem.** BG-83 found the Claude models far behind TD-Gammon (-0.79 to -1.75 points a game against `td-1ply`, each play giving away 47 to 83 millipoints), and that 55% of their half-point mistakes were hits chosen over what the position needed. The owner asked whether books on how to play and on strategy, used as retrieval, help the models play better.
- **Owner's rules.**
  - Spend: recorded test games are approved within the 100-euro-a-day cap (read as 100 dollars). The arena's ledger already held 47.62 dollars for 2026-12-26 when this ticket started. **This experiment's total stays under 60 dollars across days.** Every run passes `--max-spend-usd`, which counts the day's other runs, and the key is read only through `--env-file` from the main checkout's git-ignored `.env`, never opened.
  - No book's text is copied, downloaded or quoted; the books are copyrighted. The corpus is written for this project, from widely known theory, and says so.
  - No Docker; the arena runs one process at a time; Fable is left out as too dear; GPT is out (no credit, BG-83).
- **Goals.** A verified reading list; a corpus and a deterministic, tested retriever; the option, off by default everywhere; a committed record of every game; an honest report of whether the knowledge narrows the gap and cuts mistakes, not whether it flips the result.

## Success Criteria

- **S001-BOOKS**: a list of about eight best-regarded books with authors and years, verified on public pages (bkgm.com's catalogue), each with one line on what it teaches; on the page and in the report.
- **S002-CORPUS**: `backend/ai/src/backgammon_ai/llm/strategy/` holds Markdown files of short titled sections: the 15 non-double opening rolls and the doubles, making points, priming, slotting and splitting, when to hit and when not to, blitzes, anchors, holding games and back games, the race and the pip count, the bear-off, gammon chances; every file says it was written for this project from general knowledge, not from any one book.
- **S003-RETRIEVER**: a pure-Python retriever with no new dependency describes the position on roll and returns the best sections by BM25, three by default; it is deterministic and tested.
- **S004-OPTION**: `strategy` is an option of the LLM agent, the factories and the arena's LLM bots, and `--strategy` of both arena commands; `none` is the default everywhere and is byte for byte today's request and records; `rag` and `primer` change only what the prompt holds; the server's seats are unchanged.
- **S005-RECORDS**: a record's header names the strategy of a run (absent for `none`, so old records and new `none` records are identical); the report labels a bot played with a strategy `MODEL [STRATEGY]`, so one report lists baseline and variants side by side.
- **S006-EXPERIMENT**: the design below is played, recorded under `.knowledge/03-ai/extras/llm-strategy-2026-12/`, judged by the same judge as BG-83, and reported beside BG-83's baseline on the same dice.
- **S007-BUDGET**: the experiment spends under 60 dollars in all, and the page states what it cost.
- **S008-QUALITY-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`; the AI package's coverage kept; no test reaches a network.

## The books (verified on bkgm.com's catalogue, 2026-12-26)

Read from public catalogue pages only; no text of any book was fetched or copied.

| Book | Author | Year | What it teaches |
|---|---|---|---|
| *The Backgammon Book* | Oswald Jacoby and John R. Crawford | 1970 | The first modern all-round introduction: how to play, the opening, the cube, with history and etiquette. |
| *Backgammon* | Paul Magriel | 1976 | The classic ("the Bible"): the four game plans (running, holding, priming, attacking), opening rolls, builders, flexibility, the golden point, priming and timing, holding games and backgames, the pip count; thin on the cube and partly dated. |
| *Advanced Backgammon*, volumes 1 and 2 | Bill Robertie | 1991 | Positions grouped by concept for the improving player: priming, blitzing, anchors, back games, doubling. |
| *Backgammon for Winners* | Bill Robertie | 1993 | A beginner's guide: the rules, the aims of the opening, the opening rolls by kind (blocking, splitting the bar point, building, slotting), two sample games. |
| *New Ideas in Backgammon* | Kit Woolsey and Hal Heinrich | 1996 | Hard positions in which strong players erred: where the standard rules of thumb fail. |
| *501 Essential Backgammon Problems* | Bill Robertie | 2000 | 501 problems in 31 chapters across the whole game, each with a short explanation: openings, blitzes, anchors, priming, holding and back games, races, the bear-off, the cube. |
| *Modern Backgammon* | Bill Robertie | 2001 | What the neural-network programs, TD-Gammon's heirs, taught about checker play: efficiency, connectivity, non-commitment and robustness. |
| *Classic Backgammon Revisited* | Jeremy Paul Bagai | 2001 | 120 problems that re-examine the advice of the classic books with the bots, correcting what no longer holds. |
| *The Backgammon Encyclopedia*, volume 1 | Kit Woolsey | 2002 | 210 reference positions of the doubling cube; the cube is out of this experiment (the games are cubeless). |
| *Backgammon Boot Camp* | Walter Trice | 2004 | The modern systematic course: primes and closeouts, blitzing, anchors, the opening roll, when to hit, game plan, timing, duplication and diversification, races and the bear-off, backgames, the cube, match play. |

## The corpus and the retriever

- **Corpus.** Six Markdown files, one topic each, each with a title, a provenance note and `##` sections of 60 to 150 words: `01-openings`, `02-points-and-primes`, `03-hitting`, `04-blitz-anchors-and-back-games`, `05-race-and-bear-off`, `06-gammons`. A section is one idea that can stand alone, written in the numbering of the prompt (your points 1 to 24, from your side).
- **Position description.** From the request alone: the phase (`opening`, `contact`, `race` or `bear-off`); both pip counts; each side's blots, made points and bar; the anchors and the checkers back; the home-board points each side holds and the longest prime; whether a play hits; the roll, for an opening move.
- **Ranking.** The description becomes a bag of keywords in the corpus's own vocabulary (the roll, `hit`, `blot`, `anchor`, `prime`, `race`, `gammon`...); BM25 (Lucene's IDF, `k1` 1.5, `b` 0.75) scores each section's title and text against it; the top *k* (3 by default) are returned, ties broken by the corpus order. No model, no embedding, no network, no new dependency.
- **Modes.**
  - `none`: today's request, byte for byte.
  - `rag`: the system prompt gains a short paragraph saying that some messages carry "Strategy notes", and the user message carries the top 3 sections between the dice and the legal plays (the plays stay last).
  - `primer`: the system prompt gains the whole corpus after a short heading; it is cached with the rest.

## Requirements Analysis

**Functional Requirements**

- **F001-CORPUS**: `llm/strategy/*.md` and `corpus.py` (`Section`, `load_corpus`, `corpus_text`); sections are read from the `##` headings, a file's text before its first one (title and provenance) is not a section.
- **F002-DESCRIBE**: `position.py` (`describe`): the description above, from a `DecisionRequest`, in the mover's numbering, plus the keywords it gives.
- **F003-RETRIEVE**: `retriever.py` (`Retriever`, `retrieve`, `notes_for`): BM25 over the corpus, the notes block of the top *k*.
- **F004-PROMPT**: `prompt.py`: `system_prompt(strategy)` and `decision_message(request, notes="")`; `none` returns `SYSTEM_PROMPT` and the message it always did.
- **F005-AGENT**: `LlmAgent(strategy=...)`, `claude_agent_from_environ(..., strategy=...)`, `openai_agent_from_environ(...)`; `rag` retrieves per decision, `primer` is the system prompt.
- **F006-ARENA**: `--strategy` on `series` and `roundrobin`; `Instruments.strategy`; the LLM bots read it; record headers carry it when it is not `none`.
- **F007-REPORT**: `Game.strategy`; the report labels strategy bots `MODEL [STRATEGY]`; a new section compares each variant with its baseline over the same opponent: points per game, paired over the units of the same dice, and the equity lost per play, as a difference with its interval.

**Non-Functional Requirements**

- **N001-NO-NETWORK-IN-TESTS**: fake clients only.
- **N002-NO-SECRETS**: the records hold no key; scanned before they are committed.
- **N003-DEFAULT-UNCHANGED**: with `none`, the request, the record and the report are as before BG-86 (a test compares the request's bytes with the former builders').
- **N004-DETERMINISM**: the same position gives the same sections, in the same order.

**Edge Cases**

- **E001-RETRIEVER-EMPTY**: a position whose keywords match nothing still returns the best-scored sections by corpus order, never an empty block when the corpus is not empty (BM25 gives zero to all: the opening's general section leads).
- **E002-NO-CHOICE**: a forced decision makes no call, so it retrieves nothing.
- **E003-BAR-AND-OFF**: a mover on the bar, borne-off checkers and an opponent on the bar are described in the mover's numbering (the bar is point 25; the opponent's bar is point 0).
- **E004-UNKNOWN-MODE**: an unknown strategy word is refused with the three choices named.

**Out of Scope**

- Embeddings or a vector store; real book text; cube strategy and match play (the games are cubeless, ADR-014); a server setting for the Claude seats (the product is unchanged); GPT.

## Experiment design (fixed before any game)

- **Games.** Cubeless money games in duplicate pairs, `roundrobin MODEL td-1ply --money --duplicate --seed 20261225 --workers 12`, effort `medium`, as BG-83's `b1`, `b4` and `b6`. The pair seed depends on the run's seed and the two names alone, so the first *N* games have BG-83's dice, and a game pairs with the baseline game of the same index. The first-named bot is the model, as in the baseline.
- **Stages** (the cap each takes is the day's ledger when it starts plus its allowance):

| Stage | Model | Strategy | Games | Baseline it pairs with | Allowance |
|---|---|---|---:|---|---:|
| `s1` smoke (seed 1, not in the analysis) | Haiku 5.5 | `rag`, then `primer` | 4 each | none | 1 |
| `r1-haiku-rag` | Haiku 5.5 | `rag` | 100 | `b1-haiku-td1` | 5 |
| `r2-haiku-primer` | Haiku 5.5 | `primer` | 100 | `b1-haiku-td1` | 6 |
| `r3-sonnet-rag` | Sonnet 5.5 | `rag` | 48 | `b4-sonnet-td1` | 14 |
| `r4-opus-rag` | Opus 5.5 | `rag` | 28 | `b6-opus-td1` | 24 |

  The allowances sum to 50, under the 60 of the budget; they are estimates from BG-83's per-game costs, with the retrieved notes' extra input. If a stage costs more than its estimate, the later stages shrink (fewer games, in whole pairs) and the page says so.
- **Metrics**, each against the baseline's games of the same model and opponent:
  1. **Equity lost per play** (the sensitive measure): the judge is BG-83's, the champion at 1 ply valuing every legal play; the mean in millipoints with its cluster-robust 95% interval, and the difference from the baseline with an interval from the two standard errors. The primary question: is the difference below zero?
  2. **Points per game** against `td-1ply`, paired by unit (a pair of games on the same dice): the mean of the unit differences with its 95% interval. The games diverge after a few plays, so the pairing removes little luck; the interval is wide.
  3. **Blunders** (plays that give away more than 0.08), the share of the plays.
  4. **The hit bias**: the share of plays that hit, beside the judge's own share, and the baseline's.
  5. **Cost and latency** per game and per call, and the tokens (`rag` adds input; `primer` is cache reads).
- **Reading the result.** "Narrows the gap" means a lower equity loss with an interval for the difference that excludes zero; a change of points per game is reported with its interval and called a change only if the interval excludes zero; everything else is "not shown". No stage is repeated or extended to reach a result.
- **Known confounds, said on the page.** The models do not repeat from a seed; Sonnet's and Opus's samples are small (48 and 28 games); the baseline and the experiment ran on different days; four comparisons are made and none is corrected; the judge is cubeless, 1 ply and the TD family's, so a play it dislikes may be fine.

## Test Strategy

- **Unit**: the corpus (every file loads, every section short and titled, the 15 non-double rolls each have a section, the topics the ticket lists are present, no provenance line is missing); the description on hand-built positions (phase, blots, anchors, bar, prime, hit, race); BM25 (the ranking of known positions: an opening 6-1 gets its section first, a bear-off gets the bear-off notes, a hit available gets the hitting notes, determinism, k, ties); the prompt (`none` byte for byte, `rag` holds the sections before the legal plays, `primer` holds the whole corpus, an unknown mode is refused); the agent with a scripted fake client for each mode; the factories; the arena's flags, the instruments, the header and the report's labels and comparison.
- **Integration**: a recorded money round-robin of a fake LLM bot with `--strategy rag`, header read back, the report labelling it.
- **Manual**: the experiment itself.

## Risks

- **R001-NO-EFFECT**: the models may not use the notes; the report says so if the interval includes zero.
- **R002-COST**: the notes add input tokens, and a model may think longer; stages are sized with room, and shrink if the first ones run dear.
- **R003-BAD-ADVICE**: retrieved notes that do not fit may mislead; the system prompt says they may not apply, and the report keeps `primer`, which has no retrieval error, beside `rag` for Haiku.
- **R004-OVERLAP**: the corpus's opening plays are standard; if a model already knew them, the effect is small: that is a finding.

## Results

- **Played, 2026-12-26**: the design as written, no stage shrunk, repeated or extended. `r1-haiku-rag` 100 games (1.28 dollars), `r2-haiku-primer` 100 (1.47), `r3-sonnet-rag` 48 (8.19), `r4-opus-rag` 28 (13.99), and the smoke stage, 4 games each of `rag` and `primer` on seed 1 (0.10); 6,482 LLM calls, **25.02 dollars** of the 60, in about 1.5 hours; the ledger for the day went from 47.62 to 72.64.
- **Headline** (the page has the tables and the confidence): the models are as far behind `td-1ply` as before (-0.61 to -1.23 points a game with notes, against -0.79 to -1.75 without). The equity lost per play fell in all four combinations (-6.0, -2.2, -9.0 and -11.4 mp) with every interval including zero; points per game rose in all four and only Sonnet's paired interval excludes zero (+0.52, +0.14 to +0.91 on 24 units, with the worst baseline and four uncorrected comparisons). The share of plays that hit fell in all four and stays above the judge's. `rag` and `primer` are not told apart on Haiku; `rag` costs 5% to 10% more a game, `primer` 21%, and nothing is slower. The pooled `rag` equity difference, which the design did not plan, is -7.6 mp (-14.9 to -0.2).
- **Found on the way**: `compare_strategies` needed the standard error of the equity loss, kept in `QualityResult.loss_se` (the interval is cut at zero); a record's bots are labelled by the bots that made calls, so a pair of policies in a run with `--strategy` names none.
- **Tests**: new tests for the corpus, the description, the ranking, the prompt in each mode with `none` byte for byte, the agent, the factories, the flag, the header, the labels and the comparison, all on fake clients; the AI package at full coverage of the new code; `make check`, `make docs` and `pre-commit` green.
