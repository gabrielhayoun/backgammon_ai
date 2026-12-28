# Book RAG

Does a real strategy book, read through retrieval, help the Claude models play better against TD-Gammon? BG-86 gave them notes written for this project and found a small, unproved gain. BG-90 gave them Paul Magriel's *Backgammon* (1976), scanned from the owner's own copy, read by OCR on the owner's machine and kept there, and played BG-86's experiment again on the same dice. **The answer: not with this book, and not better than the notes.** The book left every model as far behind `td-1ply` as before (-0.96 to -1.71 points a game, every interval below zero) and did not lower the equity each play gave away: +2.9, -1.0 and -6.2 millipoints a play for Haiku, Sonnet and Opus, against the same models without notes, every interval spanning zero by 10 to 24 millipoints on each side. Against BG-86's notes the book did worse in all three combinations (by 5 to 9 millipoints a play, none proved alone; pooled, which the design did not plan, 8.2 millipoints with an interval of 0.8 to 15.6, which only just excludes zero). It did not cut the models' habit of hitting. The models' comments echo the book a little (2.4% of them repeat six words in a row of it, against 1.4% without notes), which says they read it, and not that it taught them. The experiment cost 22.86 dollars.

This page gives the question and the source, how a scanned book becomes a corpus (the OCR, its quality, the sections), the option that lets the retriever read it, the design of the experiment, the results beside BG-83's baseline and BG-86's notes, what the numbers say, the caveats and the commands. The retriever and the notes are in [LLM Strategy](18-llm-strategy.md); the models and the recording, in [LLM Players](16-llm-players.md); the tournament this builds on, in [LLM Tournament](17-llm-tournament.md); the arena, in [Arena](04-arena.md). The records, the logs and the figures are committed in `.knowledge/03-ai/extras/book-rag-2026-12/`. **The book's text is not**: nothing on this page or in the repository quotes it, and it never leaves the owner's machine.

## The question and the source

BG-86 gave the models notes written for this project and found a small, unproved gain. The owner's question was always about the books: do the models play better with what a real strategy book says? This ticket answers it for one book, and builds the way for more.

The book is *Backgammon* by Paul Magriel, 1976 (the X-22 reissue): 29 chapters in five parts (the basics; using men effectively; middle-game strategy; the endgame; advanced positional play), a glossary, tables, and a great many board diagrams. BG-86 listed it as "the Bible". It is copyrighted (all rights reserved), so the owner's own scan, a PDF of 208 images with no text layer, two book pages to a scan, sits in the git-ignored `documents/` folder, and so does everything derived from it. The owner will add more books to that folder; the tools below handle each PDF in it, one at a time.

## From a scan to a corpus

Everything in this section runs on the owner's machine and writes under `documents/derived/<book>/`, which `.gitignore` excludes (a rule for `/documents/` in the repository, beside the owner's own exclusion). `make book-corpus` does all of it for every PDF in `documents/`, and prints only numbers.

### The OCR

- **Tool.** `backend/ai/scripts/book_ocr.py`, a script that `uv run --script` runs in an environment of its own, with its two dependencies pinned in its header (pypdfium2 5.15.2 to draw the pages, `ocrmac` 1.0.1 to read them) and everything else held to what existed two weeks before the ticket (`exclude-newer`). Nothing is installed globally and nothing is added to the project. `ocrmac` calls macOS's own Vision text recogniser on the device: nothing is uploaded and no model is downloaded. It works on macOS only, which is the owner's machine.
- **What it does.** Each scan is drawn at 200 dpi; a portrait scan, which is a spread turned on its side, is turned back; each scan is cut down the middle into its two book pages; each page is read into lines of text with their boxes (`ocr.jsonl`). It resumes where an earlier run stopped.
- **First try, dropped.** RapidOCR (a pinned one-off too, 1.4.4) was run first on two pages. It was as fast (about a second a scan) and read the letters well, but lost the spaces between them in many lines ("YOUARE", a whole clause as one word), which would have wrecked both the keyword search and the models' reading. Apple's recogniser keeps them.
- **Duration.** 208 scans, 416 pages and 13,430 lines in 92 seconds under `nice -n 19` (1 minute 36 seconds with the environment's set-up), 0.45 second a scan.

### Its quality

Measured on two pages that were read by eye from their images and compared word by word with the OCR text, and on every caption of the book by pattern:

| Check | Result |
|---|---|
| A page of running text (199 words) | 3 words differ from the page: the two quotation marks round a phrase were dropped, and a long dash became a hyphen. Every letter is right. |
| A page of the glossary (166 words, bold and roman terms) | 0 differences. |
| Together | 365 words, 3 typographic differences, no misspelt word. |
| Running heads, page numbers | Found by position and dropped. |
| Board diagrams | The numbers and the checkers of some 500 drawings are read as specks and short lines, and dropped (by their size, their letters and their shape); the captions beside them are kept. A few specks may remain. |
| Captions that name the player of the second colour | 62 of the 81 that have one read the letter O as the digit zero; the chunker restores them. A move run together without its space turned up in the one caption page checked, and is left as read. |
| Layout | All 29 chapters, the introduction, the glossary and the tables were found by their big titles; the parts' divider pages, the cover, the contents and the copyright page were left out. |

So the text is good, and what limits the corpus is what a page cannot say in words: the book teaches largely through diagrams, and only their captions survive (some 750 of them, such as a position's name, who is on roll and the move in the book's notation).

### The sections

`backgammon_ai.llm.strategy.books` (pure Python, tested on invented pages) cuts the text from the layout alone. A chapter starts at its number in big letters and takes the big lines under it as its title; a sub-heading is a short line that ends no sentence, after a gap of a line and a half and before one; lines are joined, and a word cut at the end of a line is mended; a block longer than about 90 words is cut at its sentences into equal parts, a shorter one than 30 is joined to its neighbour; sections made of figures (the tables) are dropped. Each chapter is a file `NN-chapter-name.md`, headed with the book and chapter, with one `##` for each section: the format of the packaged notes, so the same loader reads it.

| | The book's corpus | BG-86's notes |
|---|---:|---:|
| Files | 32 | 6 |
| Sections | 999 | 63 |
| Words | 92,165 | 4,700 |
| Words a section | 92 on average, 30 to 152, 90% under 112 | 75 on average, 30 to 120 |

Only 172 sub-headings were found in the 416 pages (the book runs long between headings), so 834 of the 999 titles are a heading with a number (`Heading (3)`), the parts of one long block sharing their heading's words. The title counts twice in the ranking, so this makes the book's sections less distinct than the notes'.

**What the retriever finds.** The retriever is BG-86's, unchanged: it describes the position in keywords written for the notes' vocabulary and ranks with BM25. On sample positions tried before any game was played, a pure race finds the pip-count chapter's sections, a bear-off against contact the chapter on avoiding contact, a position with two anchors and a prime the priming chapters. Among the 21 opening rolls, 16 get at least one of their three sections from the chapter on opening rolls or the one on modern opening theory, and the other five get sections of other chapters that mention the roll (the book's advice for an opening roll is largely in its diagrams, whose captions are short). It was looked at and not tuned.

## The option

- **`strategy_corpus=PATH`** on the LLM agents and their two factories, and **`--strategy-corpus PATH`** on the arena's `series` and `roundrobin` commands. It goes with `rag` only (the whole book is no system prompt, and `primer` is not offered for it), and PATH is a folder of `NN-topic.md` files, or a folder of such folders, one for each book (so `documents/derived` is all the books). BG-86's packaged notes stay the default, and without the option every request, record and report is what it was.
- **The prompt is the same**: the same paragraph in the system prompt, the same heading and one line for each section, three sections between the dice and the legal plays. Only which sections differ.
- **The records name the corpus** by the folder's name and a short hash of its sections (`"strategy_corpus": {"label": "magriel-backgammon-1976", "digest": "57c630e386a17bc9"}` in the header), never by its path or its text. The report labels the bot `MODEL [rag:LABEL]`, which stays apart from `MODEL` (BG-83) and `MODEL [rag]` (BG-86), and its comparison section sets such a bot against both.
- **The path is checked before any call**: a wrong folder, or a corpus with a strategy other than `rag`, is a usage error.
- **No book text in a record**: the format holds no prompt and no retrieved section, only the dice, the plays and each call's model, latency, tokens, cost and the model's own one-line comment. Those comments are the one place the book could come back, so `backend/ai/scripts/book_corpus.py audit` counts those that share six words in a row with the corpus (it never prints them), and `redact` writes the records that are committed with each such comment replaced by a marker. The raw records stay in `documents/derived/runs/`.

## The experiment

The design was written in the ticket's spec (`.knowledge/artifacts/tickets/BG-90/spec.md`) before any game was played, as BG-86's, and changes one thing: the corpus.

- **Games.** Cubeless money games in duplicate pairs against `td-1ply`, seed 20261225, effort `medium`: BG-83's `b1`, `b4` and `b6`, and BG-86's `r1`, `r3` and `r4`, with the book. A game pairs with the baseline's game and the notes' game of the same index, and the first *N* games have their dice. Models do not repeat from a seed, so the dice repeat and the plays do not.
- **Stages.** Haiku 5.5 with 100 games, Sonnet 5.5 with 48, Opus 5.5 with 28: the baseline's sizes. Each stage's cap was the day's ledger when it started plus its allowance (3, 11 and 19 dollars, after a smoke stage under 1); no stage was shrunk, repeated or extended.
- **Metrics**, as in BG-86: the equity each play gave away, judged by BG-83's judge (the TD champion at 1 ply valuing every legal play), the points per game paired by unit of dice, blunders (a play that gives away more than 0.08), the share of plays that hit beside the judge's own, and the cost; each against the baseline's games of the same model, and, new here, against the notes' games.
- **Reading the result.** As in BG-86: "narrows the gap" means a lower equity loss with an interval for the difference that excludes zero; a change in points is called a change only if its interval excludes zero; the rest is "not shown".

## Results

### What was played and what it cost

Prices as in BG-83 (`llm/pricing.py`, USD per million tokens, input and output: Haiku 5.5 0.10 and 0.50, Sonnet 5.5 2.00 and 10.00, Opus 5.5 4.00 and 20.00). The smoke stage (4 games, seed 1, Haiku) checked that the book's sections reach the prompt and that the records name the corpus, and is in no figure below. Its first try made no call at all: this machine's network intercepts TLS, Python 3.13 refuses the interceptor's certificate in its strict mode, and every play fell back to the heuristic bot (24 seconds, nothing spent, nothing kept); the stages ran with that one verification flag cleared in a scratch-folder `sitecustomize.py` outside the repository, as Python 3.12 does, the certificate chain still verified.

| Stage | Model | Games | LLM calls | Cost, $ | Playing time |
|---|---|---:|---:|---:|---:|
| `s1` (smoke, seed 1) | Haiku 5.5 | 4 | 123 | 0.08 | 10 min |
| `m1-haiku-book` | Haiku 5.5 | 100 | 2,325 | 1.45 | 27 min |
| `m2-sonnet-book` | Sonnet 5.5 | 48 | 1,253 | 8.45 | 16 min |
| `m3-opus-book` | Opus 5.5 | 28 | 666 | 12.88 | 21 min |
| | **Total** | **180** | **4,367** | **22.86** | **1.2 hours** |

The day's ledger went from 0 to 22.86 dollars, under the 35 dollars of the experiment and the 100 of the day. Every stage ran at the sizes of the design, within its allowance (3, 11 and 19 dollars): nothing was shrunk, repeated or extended. No call fell back except 2 of Sonnet's 1,253 (a play number out of range), as in BG-86. The records are 3 files of 65 to 245 KB, and the smoke stage's.

### Points per game against `td-1ply`

Each row is the same model, the same opponent and the same dice (seed 20261225). The baseline is BG-83's `b1`, `b4` and `b6`, the notes are BG-86's `r1`, `r3` and `r4`. The paired difference is the mean over the units of the dice (a pair of games) of the points with the book less those of the other run on the same dice.

| Model | Games | With the book (95%) | With the notes (95%) | Baseline (95%) | Book less baseline, paired (95%), units | Book less notes, paired (95%), units |
|---|---:|---:|---:|---:|---:|---:|
| Haiku 5.5 | 100 | -1.18 (-1.42 to -0.94) | -1.18 (-1.39 to -0.97) | -1.25 (-1.47 to -1.03) | +0.07 (-0.24 to +0.38), 50 | +0.00 (-0.31 to +0.31), 50 |
| Sonnet 5.5 | 48 | -1.71 (-2.15 to -1.27) | -1.23 (-1.56 to -0.90) | -1.75 (-2.02 to -1.48) | +0.04 (-0.48 to +0.56), 24 | -0.48 (-1.03 to +0.08), 24 |
| Opus 5.5 | 28 | -0.96 (-1.66 to -0.27) | -0.61 (-1.12 to -0.09) | -0.79 (-1.39 to -0.18) | -0.18 (-1.05 to +0.70), 14 | -0.36 (-1.13 to +0.41), 14 |

Games won with the book: Haiku 17 of 100 (notes 16, baseline 14), Sonnet 6 of 48 (8 and 3), Opus 7 of 28 (9 and 6).

### Equity lost per play, the judge's view

The judge is BG-83's: the TD champion at 1 ply values every legal play of every decision with a choice, and a play is charged the equity it gave away against the best (mp is a thousandth of a point; a blunder gives away more than 0.08). All rows are over the games against `td-1ply` only.

| Model, source | Plays judged | Equity lost per play, mp (95%) | Blunders | Equal to the judge's | Plays that hit (judge's) |
|---|---:|---:|---:|---:|---:|
| Haiku 5.5 | 2,225 | 71.7 (64.6 to 78.7) | 28% | 41% | 22% (18%) |
| Haiku 5.5, notes | 2,173 | 65.7 (59.2 to 72.1) | 25% | 44% | 20% (17%) |
| Haiku 5.5, book | 2,325 | 74.6 (67.0 to 82.1) | 29% | 43% | 21% (16%) |
| Sonnet 5.5 | 1,367 | 83.1 (72.7 to 93.5) | 32% | 35% | 32% (21%) |
| Sonnet 5.5, notes | 1,262 | 74.1 (64.3 to 83.8) | 29% | 42% | 27% (19%) |
| Sonnet 5.5, book | 1,251 | 82.1 (73.5 to 90.7) | 32% | 39% | 33% (22%) |
| Opus 5.5 | 731 | 65.2 (49.4 to 81.0) | 27% | 46% | 26% (15%) |
| Opus 5.5, notes | 712 | 53.8 (42.6 to 65.0) | 22% | 49% | 22% (16%) |
| Opus 5.5, book | 666 | 59.0 (41.3 to 76.7) | 23% | 47% | 23% (15%) |
| `td-1ply` (all games) | 12,991 | 0.2 | 0% | 99% | 25% (25%) |

The difference, with an interval from the two standard errors (the sets of games are different games, so the intervals are independent):

| Model, comparison | Equity lost, mp, from to | Difference, mp (95% interval) | Blunders, from to | Plays that hit, from to (judge's) |
|---|---:|---:|---:|---:|
| Haiku 5.5, book against baseline | 71.7 to 74.6 | +2.9 (-7.4 to +13.3) | 28% to 29% | 22% to 21% (16%) |
| Haiku 5.5, book against notes | 65.7 to 74.6 | +8.9 (-1.0 to +18.9) | 25% to 29% | 20% to 21% (16%) |
| Sonnet 5.5, book against baseline | 83.1 to 82.1 | -1.0 (-14.5 to +12.5) | 32% to 32% | 32% to 33% (22%) |
| Sonnet 5.5, book against notes | 74.1 to 82.1 | +8.1 (-4.9 to +21.1) | 29% to 32% | 27% to 33% (22%) |
| Opus 5.5, book against baseline | 65.2 to 59.0 | -6.2 (-29.9 to +17.5) | 27% to 23% | 26% to 23% (15%) |
| Opus 5.5, book against notes | 53.8 to 59.0 | +5.2 (-15.8 to +26.1) | 22% to 23% | 22% to 23% (15%) |

### Cost and latency

| Model, source | Input tokens a call | Cached tokens a call | Output tokens a call | Per game, $ | Mean s | Fallbacks |
|---|---:|---:|---:|---:|---:|---:|
| Haiku 5.5 | 436 | 1,337 | 975 | 0.0121 | 5.7 | 0 |
| Haiku 5.5, notes | 934 | 1,452 | 960 | 0.0128 | 5.4 | 0 |
| Haiku 5.5, book | 960 | 1,452 | 1,024 | 0.0145 | 5.7 | 0 |
| Sonnet 5.5 | 553 | 1,337 | 418 | 0.1552 | 4.8 | 1 |
| Sonnet 5.5, notes | 931 | 1,452 | 444 | 0.1707 | 4.6 | 2 |
| Sonnet 5.5, book | 965 | 1,452 | 464 | 0.1761 | 4.9 | 2 |
| Opus 5.5 | 503 | 1,337 | 789 | 0.4744 | 12.9 | 0 |
| Opus 5.5, notes | 933 | 1,452 | 775 | 0.4995 | 11.9 | 0 |
| Opus 5.5, book | 991 | 1,452 | 748 | 0.4600 | 8.8 | 0 |

The full report, with the head-to-head and benchmark tables and the largest mistakes with the models' comments (those that repeated the book are marked as removed), is `.knowledge/03-ai/extras/book-rag-2026-12/report.md`, and its figures `results.json`.

### Did the models use what they read?

BG-86 could not say. The comments give a weak answer here: a comment that shares six words in a row with the book is counted by `book_corpus.py audit` (it never prints them). Over the models' comments:

| Run | Comments | Sharing six words with the book |
|---|---:|---:|
| Baseline, no notes (BG-83) | 4,323 | 62 (1.4%) |
| BG-86's notes | 4,147 | 71 (1.7%) |
| The book (this ticket) | 4,242 | 101 (2.4%) |

Most of those runs are ordinary backgammon phrases that the models use anyway (the baseline's 1.4% is the rate by coincidence); the book's 0.9 points above it are about 40 comments in which a model took a phrase from what it was shown. The models read the book; the plays barely changed.

## What the numbers say

1. **The gap to TD-Gammon is as before. Certain.** With the book every model still loses to `td-1ply` with an interval of points per game entirely below zero (Opus's, the closest, -1.66 to -0.27) and gives away 59 to 82 millipoints a play against 0.2 for the network.
2. **The book did not lower the equity lost per play. Fairly sure.** The differences from the baseline are +2.9, -1.0 and -6.2 mp, the intervals 20 to 47 mp wide and centred near zero; pooled by inverse variance (exploratory, as in BG-86) +0.7 mp (-7.1 to +8.4). Points per game moved +0.07, +0.04 and -0.18, none proved (pooled +0.04, -0.21 to +0.30). A true effect of the size BG-86 hinted at (7 to 8 mp a play) is not excluded, and nor is none.
3. **The book did no better than the notes, and probably worse. Suggestive only.** In all three combinations the book's equity lost is higher than the notes' (+8.9, +8.1, +5.2 mp), and the points per game are lower for Sonnet (-0.48) and Opus (-0.36), equal for Haiku; no single difference is proved. Pooled, the book is worse by 8.2 mp (0.8 to 15.6), which only just excludes zero and which the design did not plan, so it is a lead and not a finding.
4. **The book did not reduce the hit habit. Fairly sure.** The share of plays that hit stays at 21% to 33%, above the judge's 15% to 22% and level with the baseline's (22%, 32%, 26%); the notes had brought them down a little (20%, 27%, 22%). BG-83 found that most of the models' big mistakes were hits chosen over what the position needed, and neither source cured it.
5. **BG-86's one proved comparison did not repeat.** Sonnet's points per game with the notes (+0.52, 0.14 to 0.91) was one interval of four that excluded zero, with the worst baseline, and BG-86 called it a draw that regresses towards the middle. With the book Sonnet plays as before (-1.71 against -1.75), which fits that reading: Sonnet's baseline run may simply have been unlucky. It does not refute the notes' small gain, which this experiment did not play again.
6. **A book costs little.** The book's three sections add about 25 to 60 uncached input tokens a call to the notes' (960, 965 and 991 against 934, 931 and 933; the notes' sections are shorter), and 0.0145, 0.1761 and 0.4600 dollars a game against 0.0128, 0.1707 and 0.4995. Latency and fallbacks are as without it (Opus's 8.8 seconds against 11.9 is probably a lighter day on the API, not the book: it wrote as much, 748 output tokens against 775).
7. **What the experiment does not say.** Why. These are guesses, none tested: (a) most of this book's teaching is in its diagrams, of which only the captions survive, and a model that cannot see the board gets little from a paragraph that begins "in Position 3"; (b) the retrieval is the notes' (its keywords were written in the notes' words, and the book's sections share their heading's words), so it may often hand over the wrong sections, which the prompt warns may not apply; (c) the models may know this classic already, as BG-86 suspected of the standard openings; (d) it dates from 1976, before the neural-network bots changed the theory of the opening and of hitting, and BG-83's judge is one of those bots. Whether another book (the modern ones in BG-86's list), a better retrieval (embeddings, the diagrams read as positions) or a different use (the whole book as a primer) would do better was not measured.

## Caveats

- **Sample sizes.** 100, 48 and 28 games, 50, 24 and 14 independent units of dice; the equity intervals are 20 to 47 mp wide for differences of 1 to 9 mp, so an effect of the size that matters could not be told from zero with these games.
- **Runs from other days.** The baseline was played on 2026-12-25 and 26, the notes' on 2026-12-26 and the book's on 2026-12-28; models change under their names, and a model cannot be replayed from a seed, so the same dice do not mean the same game. The pairing removes the luck of the rolls only until two games diverge, after a few plays.
- **Several comparisons, no correction**, and two pooled estimates that the design did not plan.
- **One book, one OCR, one retrieval.** The OCR is good (see its quality above) but the diagrams are lost, only 172 sub-headings gave the sections their titles, and the retriever was the notes' on purpose, so this tests "a real book through the same pipeline", not the best use of a book.
- **One judge, one opponent**, as in BG-86: the TD champion at 1 ply, cubeless and the family of the opponent; only `td-1ply` was played.
- **Equity lost compares different games.** The games with and without the book diverge, so the decisions compared are not the same positions.
- **The comments are redacted** where they share six words with the book: 101 of 4,242 comments are a marker in the committed records, and in the report's list of the largest mistakes. The numbers (points, equity, tokens, costs) are those of the unredacted records, which stay in `documents/derived/runs/` on the owner's machine.
- **Prices** are those of 2026-12-25, as in BG-86.

## Reproducing it

The book and its derived text never leave the owner's machine, so the experiment can be run again only by someone who has the book. With the PDF in `documents/` (and, optionally, `documents/NAME.json` naming it, such as `{"title": "...", "author": "...", "year": 1976, "slug": "magriel-backgammon-1976"}`):

```bash
make book-corpus                                    # OCR and sections: documents/derived/magriel-backgammon-1976/
EX=.knowledge/03-ai/extras/book-rag-2026-12; RAW=documents/derived/runs; CORPUS=documents/derived/magriel-backgammon-1976
stage() {  # NAME GAMES MODEL CAP
  uv run backgammon-arena roundrobin $3 td-1ply --money --duplicate --games $2 --seed 20261225 --workers 12 \
    --env-file .env --record $RAW/$1 --max-spend-usd $4 --strategy rag --strategy-corpus $CORPUS \
    --json $EX/logs/$1.log.json > $EX/logs/$1.txt 2> $EX/logs/$1.err
}
stage m1-haiku-book 100 claude-haiku-5-5 3.08       # the caps are the day's ledger when the stage started plus its allowance
stage m2-sonnet-book 48 claude-sonnet-5-5 12.53
stage m3-opus-book 28 claude-opus-5-5 28.98
```

Every stage reads the keys with `--env-file .env` and never shows them; one arena process at a time, as the ledger is not locked across processes. The records that may be committed are made from the raw ones, and checked:

```bash
for s in m1-haiku-book m2-sonnet-book m3-opus-book; do
  uv run python backend/ai/scripts/book_corpus.py redact $CORPUS $RAW/$s $EX/records/$s
done
uv run python backend/ai/scripts/book_corpus.py audit $CORPUS $EX         # 0 comments sharing six words
BASE=.knowledge/03-ai/extras/llm-tournament-2026-12/records; NOTES=.knowledge/03-ai/extras/llm-strategy-2026-12/records
uv run backgammon-arena llm-report $BASE/b1-haiku-td1 $BASE/b4-sonnet-td1 $BASE/b6-opus-td1 \
  $NOTES/r1-haiku-rag $NOTES/r3-sonnet-rag $NOTES/r4-opus-rag $EX/records/m1-haiku-book $EX/records/m2-sonnet-book \
  $EX/records/m3-opus-book --judgments judgements-1ply.jsonl.gz --results $EX/results.json > $EX/report.md
```

To use the book with other code: `LlmAgent(..., strategy="rag", strategy_corpus=Path("documents/derived/magriel-backgammon-1976"))`, or `claude_agent_from_environ(environ, strategy="rag", strategy_corpus=...)`. To see what the retrieval gives for a position without calling a model, `backgammon_ai.llm.strategy.retriever.notes_for(request, retriever=Retriever(load_external_corpus(path).sections))` returns the block a `rag` message carries.

## What is committed, and what is not

Committed, in `.knowledge/03-ai/extras/book-rag-2026-12/`:

- `records/`, one folder for each stage: the gzipped JSON Lines records (format in [LLM Players](16-llm-players.md)); the header's `strategy_corpus` holds the label and the digest, and each comment that repeated six words of the book is a marker;
- `logs/`: each stage's report, timing and spend (`.txt`, `.err`) and its match log (`.log.json`), and `stages.log`, the start and end of each stage with its cap;
- `report.md` and `results.json`: the report over the baseline, the notes' and the book's stages, judged;
- `smoke/`: the smoke stage, outside the analysis.

The code is `backend/ai/scripts/book_ocr.py`, `backend/ai/scripts/book_corpus.py` and `backend/ai/src/backgammon_ai/llm/strategy/books.py`, and the spec and plan are `.knowledge/artifacts/tickets/BG-90/`.

**Not committed, and ignored by `.gitignore`:** the PDF, its OCR (`ocr.jsonl`), the sections (`NN-chapter.md`), the raw records and every index, all under `documents/`. No test, page or log holds a line of the book: the tests use invented text, and a check of every changed file for a run of six words in a row with the corpus found none.
