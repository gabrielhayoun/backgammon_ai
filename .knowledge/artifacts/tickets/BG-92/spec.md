# Spec: The ladder, Claude's wins against PubEval and the TD networks, judged by GNU Backgammon

**File:** `.knowledge/artifacts/tickets/BG-92/spec.md`
**Task ID:** BG-92
**Created:** 2026-12-28
**Status:** Implemented

---

## Overview

- **Summary.** BG-91 measured the LLM players by the equity each move gave away, as the champion network judged it. On 2026-12-28 the owner asked for results that people outside backgammon can read: games won against named opponents, category by category, with the error per move kept as a bonus for the curious. The owner also pointed out that every opponent and the judge were networks this project trained. So PubEval (Tesauro's published evaluator of 1993) joins as an outside opponent, and GNU Backgammon, the free engine strong players grade their own games with, becomes an outside judge.
- **The categories.** Claude alone, Claude with the strategy notes (BG-86), and Claude with TD Expert Deep's advice (BG-91); Haiku also with the book (BG-90). Each meets PubEval, the champion (`td-1ply`) and TD Expert Deep (`td-expert-deep-1ply`).
- **Owner's rules.** Spend stays within the 100-dollar day, the keys are read only through `--env-file`, every game is recorded, no Docker. GNU Backgammon is GPL: it is never a dependency of the project, and runs beside it only, with the owner's approval of 2026-12-28.

## Success Criteria

- **S001-LADDER**: each of Haiku, Sonnet and Opus plays the three opponents alone, with the notes and with the advice, in cubeless money games in duplicate pairs; Haiku also with the book. The champion's column uses BG-83's seed (20261225) and the others BG-91's (20261228), so the dice of the new cells match the earlier ones.
- **S002-ENGINES**: the champion and TD Expert Deep each play PubEval 2,000 games, on the same terms.
- **S003-JUDGE**: `backend/ai/scripts/gnubg_judge.py` judges every decision with a choice in the records with GNU Backgammon's networks (the `gnubg-nn` package, built from the GNU sources), as its "world class" analysis does: every play at 0 ply, then the best (up to eight within 0.16) and the play made, two rolls deep, in cubeless money equity. It loads the package only when run with `uv run --with gnubg-nn==1.1.0a11`.
- **S004-PROTOCOL**: the report's judging of records takes any `Valuer`, a protocol with `value(request, chosen)`, so the outside judge reuses the walk through the records and gives judgements of the same shape.
- **S005-REPORT**: the page gives the games won out of 10 for each category and opponent, the three models averaged with equal weight, with each model's games; GNU Backgammon's error per move for every condition, beside its own scale; and the cost of a game.

## Experiment design (fixed before any game)

- **Games a cell.** Haiku 60, Sonnet 48 and Opus 28, the sizes of the earlier cells; the notes of Sonnet and Opus against PubEval and TD Expert Deep 24 and 16, added to complete the category within the owner's quoted budget.
- **Existing cells.** The earlier games fill the cells already played: the conditions against the champion (BG-83, BG-86, BG-90) and against TD Expert Deep (BG-91).
- **Measures.** Wins out of 10 with a 95% interval; points per game in the report; GNU Backgammon's error per move with a 95% interval over the games, and its share of blunders (over 0.08).

## Test Strategy

- Unit tests (`backend/ai/tests/test_gnubg_judge.py`) with a stand-in for GNU Backgammon: the equity of the chances, a side's row, the three ways to win, the best play found and the play made charged, the play made valued deep even when the screen drops it, and a record judged once per choice and written.
- Manual: the stages with the owner's keys, under the daily cap; the judge over every record with the real package.

## Risks

- **GNU Backgammon is not perfect either.** Two rolls deep, it is the standard of strong players' analysis; the page gives its scale, from the GNU Backgammon manual, with that caveat.
- **Wins need games.** A cell of 28 games has an interval of about 3.5 games in 10; the page shows each count, and the error per move stays the sensitive measure.
- **Licences.** The judge's script holds no GNU code; the package is fetched by `uv` beside the project, never declared, never in the image.

## Results

See `.knowledge/03-ai/24-the-ladder.md`.
