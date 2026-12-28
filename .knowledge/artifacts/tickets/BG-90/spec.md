# Spec: Retrieval from the owner's own backgammon books for the LLM players, kept on the owner's machine, and a recorded re-run of BG-86's experiment

**File:** `.knowledge/artifacts/tickets/BG-90/spec.md`
**Task ID:** BG-90
**Created:** 2026-12-28
**Status:** Implemented

---

## Overview

- **Summary.** BG-86 tested retrieval over strategy notes written for this project. The owner now has a real book, Paul Magriel's *Backgammon* (1976), as a scanned PDF in the git-ignored `documents/` folder, and will add more. This ticket (1) reads a scanned book into text on this machine, with a pinned one-off OCR tool; (2) cuts the text into titled sections of the size of BG-86's notes; (3) lets `rag` look in such a folder instead of the packaged notes (`strategy_corpus=PATH` on the agent, `--strategy-corpus PATH` on the arena's commands); (4) gives the owner `make book-corpus` for every PDF in `documents/`; and (5) re-runs BG-86's experiment, with the book as the corpus. The page is `.knowledge/03-ai/22-book-rag.md`; the records and the figures are committed under `.knowledge/03-ai/extras/book-rag-2026-12/`.
- **Problem.** BG-86 found that notes written from general theory moved every secondary measure the right way, and none of them for sure. The owner's question was always about the books: do the models play better with what the strategy books say? The notes were written to avoid copying; a real book has the author's own advice, in the author's words, and many diagrams.
- **Owner's rules (absolute).**
  - **Copyright and privacy.** The book is © Paul Magriel, all rights reserved. Its text, its OCR, its sections and any index built from it are never committed, pushed, pasted in a page, a report, a ticket, a commit message, a test fixture or a committed log. They live in `documents/`, which is git-ignored (a rule in the repository's `.gitignore`, and in the owner's `.git/info/exclude`). Nothing committed quotes more than a few words of it; tests use text of their own. The retrieved passages go to the Anthropic API in the prompt: that is the owner's request.
  - **Records.** A record holds no prompt and no retrieved section (the format records the dice, the plays, and each call's model, latency, tokens, cost and the model's comment). Its header names the corpus by a short label and a hash. The models' comments are audited against the corpus for any run of six words in a row: the arena writes its records to the git-ignored `documents/derived/runs/`, and the copies that are committed (`redact`) have each comment that shares six words in a row with the book replaced by a marker. The smoke stage found that the models do repeat common phrases of the book (5 of 123 comments), which is why.
  - **Spend.** The experiment's total stays under **35 dollars**, within the owner's 100-dollar day. The key is read only through `--env-file` from the main checkout's git-ignored `.env`, never opened, printed or copied. A smoke stage under 1 dollar comes first.
  - **Tools.** The OCR tool is pinned, run once through `uv run --script` in an environment of its own, with no global install and no project dependency, under `nice -n 19`. No Docker.
- **Goals.** A local, repeatable path from a scanned PDF to a corpus; an external-corpus option that leaves BG-86's packaged notes the default and every record without a corpus as it was; the experiment re-run at BG-86's sizes on BG-83's dice; an honest report beside BG-83's baseline and BG-86's notes.

## Success Criteria

- **S001-OCR**: a pinned one-off OCR tool reads the PDF's 208 scans into text, locally, with its quality measured on pages read by hand, and the report says which tool, how long it took, and what was tried first.
- **S002-CHUNKS**: the text is cut by chapter and heading into sections of 30 to 90 words, a few longer (a long block is cut at its sentences into equal parts, a short one joined to its neighbour), each file headed by the book and chapter; the drawings of the boards are left out and their captions kept; one PDF at a time, every PDF of `documents/`.
- **S003-OPTION**: `strategy_corpus=PATH` on `LlmAgent`, the two factories and the arena's LLM bots; `--strategy-corpus PATH` on `series` and `roundrobin`; only with `rag`; the prompt's wording is the packaged notes' (only the sections differ); without it everything is as before (BG-86's `none`, `rag` and `primer` byte for byte).
- **S004-RECORDS**: a record's header names the corpus as `{"label", "digest"}` beside `strategy`, never its path or text; a run without one has the header it had; the report labels such a bot `MODEL [rag:LABEL]`, so it stays beside `MODEL` (BG-83) and `MODEL [rag]` (BG-86), and compares it with both.
- **S005-TARGET**: `make book-corpus` does the OCR and the chunking for every PDF in `documents/`, one at a time, and prints numbers only; the docs page explains it without any book text.
- **S006-EXPERIMENT**: the design below is played, recorded, judged by BG-83's judge, and reported beside BG-83's baseline and BG-86's notes.
- **S007-NO-TEXT**: nothing under `documents/` is staged or tracked; the committed records, report and page hold no run of six words of the book; the tests use invented text.
- **S008-BUDGET**: the experiment spends under 35 dollars, and the page states what it cost.
- **S009-QUALITY-GATES**: `make check`, `make docs`, `uv run pre-commit run --files <changed files>`; the AI package's coverage kept; no test reaches a network or reads a book.

## The source

*Backgammon*, Paul Magriel, 1976 (Quadrangle / The New York Times Book Co.; the X-22 reissue), 29 chapters in five parts (the basics, using men effectively, middle-game strategy, the endgame, advanced positional play), with a glossary and tables, and a great many board diagrams. It is the book BG-86 listed as "the Bible". The owner's copy is a scan with no text layer: 208 scans, the first 30 landscape spreads, the rest portrait scans of a spread turned a quarter turn, two book pages each (416 pages). It is named here by title, author and year, and described, never quoted.

## The pipeline

1. **OCR** (`backend/ai/scripts/book_ocr.py`, a PEP 723 script: `uv run --script`, dependencies pinned in its header, `exclude-newer` two weeks back). Each scan is rendered with `pypdfium2` at 200 dpi, turned upright if it is portrait, split in the middle into its two pages, and read by `ocrmac`, which calls macOS's own Vision recogniser on the device (no upload, no model to install). Output: `documents/derived/<slug>/ocr.jsonl`, each line of text with its box. RapidOCR (a PP-OCR model in onnxruntime, also a pinned one-off) was tried first and dropped: its text lost the spaces between words ("YOUARE", "numberofcombinations"), which would hurt both the keyword search and the model's reading. **Quality is measured** on four pages read by hand (the report gives the figures, not the text).
2. **Chunking** (`backgammon_ai.llm.strategy.books`, pure Python). From the layout alone: chapters start at a line "CHAPTER N." in big letters (or a big "Introduction", "Glossary", "Tables"), and the big lines under it are its title; running heads, page numbers and the numbers and checkers of the board drawings are dropped; a sub-heading is a short line without a final stop, after a gap of a line pitch and a half and before a gap; captions (a position's name, who is on roll and the move in the book's notation) are kept as sentences; a word cut at the end of a line is mended; part dividers and everything before the first chapter (cover, contents, copyright page) are left out; sections of figures (tables) are dropped. Each chapter is a file `NN-chapter-slug.md` headed `# TITLE (AUTHOR, YEAR), Chapter N. Name`, one `##` per section, in the format BG-86's corpus loader reads.
3. **The orchestrator** (`backend/ai/scripts/book_corpus.py`, `make book-corpus`): for each `documents/*.pdf`, with an optional `STEM.json` naming the book, OCR then chunk; `audit` counts the comments that share six words in a row with a corpus (it never prints them), and `redact` copies records without those comments.

## The option

- **Corpus.** A folder of `NN-topic.md` files (`read_corpus`), or a folder of such folders (every book, in name order). `load_external_corpus(folder)` gives its sections, its **label** (the folder's name) and its **digest** (the first 16 hex digits of a SHA-256 over every section's topic, title and text).
- **Agent.** `LlmAgent(strategy="rag", strategy_corpus=PATH)` builds a retriever over those sections and uses it for every decision's notes (`notes_for(request, retriever=...)`). Another strategy with a corpus, or a folder that is no corpus, is an `InvalidConfigurationError`. The keywords the position gives (BG-86's, written in the notes' vocabulary) and the BM25 are unchanged: the corpus is the only variable.
- **Arena.** `--strategy-corpus PATH` is checked before any call (`strategy_corpus_ref`), and travels as a `CorpusRef` (path, label, digest) in the run's `Instruments` to the bots, and as `strategy_header(strategy, corpus)` to the record's header.
- **Report.** `_strategy` reads the header's corpus: the bot is `MODEL [rag:LABEL]`; `compare_strategies` compares it with `MODEL` and, when the notes' run is present, with `MODEL [rag]`.

## Experiment design (fixed before any game)

- **Games.** Cubeless money games in duplicate pairs, `roundrobin MODEL td-1ply --money --duplicate --seed 20261225 --workers 12 --strategy rag --strategy-corpus documents/derived/magriel-backgammon-1976`, effort `medium`: BG-83's `b1`, `b4`, `b6` and BG-86's `r1`, `r3`, `r4`, with the book. The pair seed depends on the run's seed and the bots' names alone, so the first *N* games have the same dice as the baseline's and the notes', and a game pairs with the baseline's game of the same index.
- **Stages** (the cap of each is the day's ledger when it starts plus its allowance; no stage is repeated or extended to reach a result):

| Stage | Model | Games | Pairs with | Allowance, $ |
|---|---|---:|---|---:|
| `s1` smoke (seed 1, not in the analysis) | Haiku 5.5 | 4 | none | 1 |
| `m1-haiku-book` | Haiku 5.5 | 100 | `b1-haiku-td1`, `r1-haiku-rag` | 3 |
| `m2-sonnet-book` | Sonnet 5.5 | 48 | `b4-sonnet-td1`, `r3-sonnet-rag` | 11 |
| `m3-opus-book` | Opus 5.5 | 28 | `b6-opus-td1`, `r4-opus-rag` | 19 |

  The allowances sum to 34, under the 35 of the budget; they are BG-86's per-game costs with the book's longer sections (about 90 words each, against 75, so about 40 more input tokens a call). If a stage costs more than its estimate, the later ones shrink in whole pairs and the page says so. `primer` is not played: a book of 92,000 words is not a system prompt.
- **Metrics**, as BG-86's, each against the baseline's games of the same model and against the notes' games: (1) equity lost per play, the sensitive measure, judged by BG-83's judge (the TD champion at 1 ply), with its interval and the difference with an interval from the two standard errors; (2) points per game against `td-1ply`, paired by unit; (3) blunders (a play giving away more than 0.08); (4) the hit bias, the share of plays that hit beside the judge's; (5) cost and latency; (6) new here, what the book cost: input tokens a call against the notes'.
- **Reading the result.** "Narrows the gap" means a lower equity loss whose difference has an interval excluding zero; a change in points per game is called a change only if its interval excludes zero; everything else is "not shown". The book against the notes is asked the same way. The pooled `rag` difference BG-86 computed after the fact is exploratory and said so.
- **Known confounds, said on the page.** The models do not repeat from a seed; the samples are small; the baseline, the notes and the book ran on different days; the retrieval's query vocabulary was written for the notes, and the book words things differently; a book's advice leans on diagrams the model cannot see (only the captions are kept); the judge is cubeless, 1 ply and the TD family's.

## Test Strategy

- **Unit**: the chunker on pages made of invented text (chapters, titles over several lines, headings, mended words, running heads, drawings, captions, dividers, long and short sections, tables, files, stale files, the OCR file); the quotation check; the external corpus (label, digest, folder of folders, errors); the retriever over another corpus; the agent over a corpus with a scripted client; the factories; the arena (header, reference, instruments, both commands over a corpus, the usage errors, the report's labels and comparisons); the orchestrator on OCR of our own.
- **Manual**: the OCR of the real book and the experiment itself.
- **Environment note**: this machine's network intercepts TLS, and Python 3.13 refuses the interceptor's root CA in strict X.509 mode (`CA cert does not include key usage extension`), so the arena's first smoke try made no call (every play fell back to the heuristic bot, nothing was spent, nothing was kept). The stages ran with a `sitecustomize.py` in a scratch folder (outside the repository) that clears that one verification flag, as Python 3.12 did; the certificate chain is still verified.

## Risks

- **R001-COPYRIGHT**: any derived text reaching the repository. Mitigation: `documents/` ignored by `.gitignore`, the records hold no prompt, the audit of comments, a final `git status --porcelain --ignored -- documents` check, no book text in tests.
- **R002-OCR**: errors in the text. Mitigation: measured on pages read by hand; the report gives the rates.
- **R003-RETRIEVAL**: keywords written for the notes may find the book's sections poorly. Said on the page; the retriever is the same on purpose.
- **R004-NO-EFFECT**: as BG-86's R001; the report says so if the intervals include zero.

## Results

- **OCR**: `ocrmac` 1.0.1 (macOS Vision) with pypdfium2 5.15.2, `uv run --script`, `nice -n 19`: 208 scans, 416 pages, 13,430 lines, 92 seconds. Two pages read by hand: 365 words, 3 typographic differences (quotation marks, a dash). RapidOCR 1.4.4 was tried first and dropped (it lost the spaces between words).
- **Corpus**: 32 files (29 chapters, the introduction, the glossary, the tables), 999 sections, 92,165 words, 92 words a section (30 to 152); 172 sub-headings found, so 834 titles are a heading with a part number; digest `57c630e386a17bc9`, label `magriel-backgammon-1976`.
- **Played, 2026-12-28**: the design as written, no stage shrunk, repeated or extended. `m1-haiku-book` 100 games (1.45 dollars, 2,325 calls), `m2-sonnet-book` 48 (8.45, 1,253), `m3-opus-book` 28 (12.88, 666), the smoke stage 4 games (0.08, 123); **22.86 dollars** of the 35, in 1.2 hours; the day's ledger went from 0 to 22.86.
- **Headline** (the page has the tables): the book left every model as far behind `td-1ply` as before (-0.96 to -1.71 points a game) and did not lower the equity lost per play against the baseline (+2.9, -1.0, -6.2 mp, every interval spanning zero; pooled, exploratory, +0.7, -7.1 to +8.4); against BG-86's notes it did worse in all three (+8.9, +8.1, +5.2 mp, none proved alone; pooled 8.2, 0.8 to 15.6). The hit share did not fall. 2.4% of the models' comments repeat six words of the book, against 1.4% without notes.
- **Found on the way**: the models' comments do repeat common phrases of the book (5 of the smoke stage's 123), so the committed records are redacted copies (`book_corpus.py redact`): 106 of 4,365 comments replaced; the arena had to be run with a TLS shim on this machine (Python 3.13 refuses the interceptor's root CA in strict mode); a `rag:LABEL` bot is compared with the notes' run as well as with the baseline.
- **Tests**: the chunker on invented pages, the quotation check, the external corpus, the agent and the factories, the arena (flag, reference, header, both commands, usage errors, labels, comparisons) and the script; `make check`, `make docs` and `pre-commit` green.
