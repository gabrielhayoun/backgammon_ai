# Spec: Shareable clips of the recorded games

**File:** `.knowledge/artifacts/tickets/BG-89/spec.md`
**Task ID:** BG-89
**Created:** 2026-12-28
**Author:** Hayoun-Gabriel
**Status:** Review (implemented on `ft/BG-89-shareable-clips`, uncommitted)

---

## Overview

- **Summary.** `make clip` turns a game of an arena record, or a stretch of one, into a short vertical
  video that the owner can post on TikTok or a similar app: the real board plays each move with the dice,
  and the model's comment is a caption. Five candidate stretches are chosen from the tournament's records
  with a reason for each, and three are rendered.
- **Problem.** The tournament's games (BG-83, BG-86) hold every roll, play and comment, but a person cannot
  watch a JSON Lines file. The most striking moments (Opus's double hit, its comeback against TD-Gammon)
  deserve a form that is shared.
- **Goals.** One command, native, from a record to a clip; the board in the clip is the app's own;
  nothing is uploaded; the large files stay out of git.

## Success Criteria

- **S001-CLIP**: `make clip RECORD=... GAME=... [MOVES=a-b]` writes an animated WebP and a WebM, 9:16, at
  most 60 seconds, with a title card, each roll and play, the comment as a caption, and an end card.
- **S002-BOARD**: the pictures of the board are the app's `Board`, drawn in muted headless Chromium.
- **S003-CANDIDATES**: a list of five candidates with a reason each, in a page and in a manifest that
  regenerates each; three clips rendered from it and looked at.
- **S004-NOTHING-UPLOADED**: no network call beyond the local dev server; no key, no model.
- **S005-QUALITY**: `make check`, `make docs` and `pre-commit` pass.

## Requirements Analysis

**Functional Requirements**

- **F001-CONVERT** (`backend/ai/scripts/clip_data.py`): reads a record with `read_record` and replays the game
  with the engine (`walk_session`, `apply_move`), and writes the clip's JSON: a frame for the start position,
  for each roll (its dice), for each checker move (the position after it, the move, the play's notation, the
  model's comment) and for a roll that cannot be played; each with its time. It lists a record's games and a
  game's steps (`--list`), refuses a clip over 60 seconds with the advice to cut it, and names the bots as a
  person would ("TD-Gammon 1-ply").
- **F002-PAGE** (`frontend/dev/clip.html`, `src/dev/clip/`): draws a frame on the real `Board` at the clip's
  width in a theme, from the side of the viewer, with the two points of the latest move outlined;
  `window.showClipFrame(frame)` draws one and returns when it is on screen.
- **F003-BOARDS** (`frontend/e2e/clip/boards.spec.ts`): draws every frame, takes a screenshot of the board,
  shares one picture between frames that draw the same thing, writes `boards.json` and the theme's colours.
- **F004-COMPOSE** (`backend/ai/scripts/compose_clip.py`, Pillow): lays out the title card, the play pictures
  (names with their checker colour and pip counts, the roll and the play, the caption panel, as large as it
  fits) and the end card; writes the animated WebP, the cover, the pictures, a timeline and a player page.
  Refuses a clip over 60 seconds.
- **F005-VIDEO** (`frontend/e2e/clip/video.spec.ts`): films the player page with Playwright's own recorder
  to a WebM (720 x 1280).
- **F006-RUNNER** (`frontend/scripts/clip.ts`, `clip-args.ts`, `make clip`, `make clips`, `make clip-smoke`):
  runs the four steps for one clip, a list of candidates (`ID=`) or all (`make clips`), starting the Vite
  dev server once on port 3189 and stopping it.
- **F007-MANIFEST** (`.knowledge/03-ai/extras/shareable-clips/clips.json`): the five candidates with record,
  game, steps, viewer, hook and reason.
- **F008-DOCS**: the page `03-ai/21-shareable-clips.md` (format, how to make one, the candidates, the MP4
  conversion), `frontend/README.md`, `AGENTS.md`, the daily workflow, the Makefile's help.

**Non-Functional Requirements**

- **N001-MUTED**: Chromium only, headless (which Playwright mutes), Playwright's default arguments, the app's
  sound off through BG-85's storage state. Never WebKit or Firefox.
- **N002-NO-GLOBAL-TOOL**: nothing installed; Pillow is already a dev dependency (BG-79).
- **N003-LEGIBLE**: 1080 x 1920; words at 37 px or more; nothing in the top 100 or the bottom 230 pixels
  (the platforms' own controls); a comment stays on screen 1.8 s plus 55 ms a character.
- **N004-SMALL-REPO**: the clips go to `frontend/clips/` (git-ignored); the pre-commit hook refuses files
  over 500 KB.
- **N005-NO-PERSONAL-DATA**: a clip holds the bots' names and the models' comments, which the records hold.

## Design

```
record.jsonl.gz --clip_data.py--> clip.json --boards.spec.ts (Vite /dev/clip, Chromium)--> boards/*.png
                                         \--------------- compose_clip.py (Pillow) <------------/
                                                          --> NAME.webp, frames/, poster.png, player.html
                                                          --video.spec.ts (Playwright recorder)--> NAME.webm
```

The clip's data is the contract between the Python and the page: positions are the engine's counts (26 for
each side, in that side's pip numbers), so the page validates them with the domain's `createBoardPosition`
and works nothing out (ADR-003).

## Decisions (Q###)

- **Q001. The scripts live in `backend/ai/scripts/`, not in the package.** They are tooling, like
  `backend/server/scripts/`, import the package and Pillow (a dev dependency, which a package must not
  need), and are tested from `backend/ai/tests/` through `pythonpath` and `mypy_path`.
- **Q002. A clip is a slide show of pictures, one for each checker move, with the points of the move
  outlined.** The pictures are composed with Pillow, as the ticket says, so the board's own hop animation
  is not filmed; a play with four checkers is four pictures.
- **Q003. Both outputs.** The animated WebP is made by Pillow, with no encoder. The ticket allowed a WebM if
  Playwright's recorder gave a good result: it does (VP9, 720 x 1280, about 0.8 Mbit/s, sharp text; the first
  frame is black and the title card is on screen from 0.4 s), so the WebM is made by default, in real time
  (`--no-webm` skips it). It is 720 pixels wide, not 1080: the recorder films a page that scales the
  1080-pixel pictures down.
- **Q004. MP4 is the owner's.** It needs ffmpeg, a global install. The page gives one command, and says that
  it was not run here.
- **Q005. Numbers are the report's.** `GAME` is the session's `index` (the `#n` of the tournament report) and
  `MOVES` a range of the step numbers (`n`) that the report and `--list` show; the start frame is the position
  before the first step, so a clip should start on a roll and end on a play.
- **Q006. The viewer.** The side the models talk for is at the bottom by default (White when both talk);
  `VIEWER=` chooses. The notation is the mover's own numbering.
- **Q007. The 60 seconds are a hard limit,** enforced by the converter (with the advice to cut) and again by
  the composer. A comment's time on screen is 1.8 s plus 55 ms a character, at most 9 s.
- **Q008. One theme.** Midnight, dark, with white (cream) and orange checkers, which read well on a phone; its
  colours are read from the preset, not copied.
- **Q009. The cube stays on the board.** The records are cubeless; the board draws its cube in the middle at
  its starting face (`64`). Hiding it would change the real component for no one's benefit.
- **Q010. The safe area.** Nothing in the top 100 and the bottom 230 pixels (tested by comparing those bands
  with an empty picture). The caption's panel is as tall as its words and ends by pixel 1670.
- **Q011. Fonts.** Pillow's bundled sans-serif (Aileron), the only font needing no install; bold is a thin
  stroke.
- **Q012. The candidates are a manifest and a page.** Five are listed, each with a command; three are rendered
  (`double-hit`, `closeout`, `td-backgammon`). The manifest is under `03-ai/extras/` beside the records.
- **Q013. The test of the render.** One short clip at 270 pixels is composed in a test from synthetic board
  pictures (no browser in `make check`); `make clip-smoke` runs the whole pipeline, with the real board, at
  270 pixels in about 20 seconds.
- **Q014. Ports.** Only the Vite dev server, on 3189 (`CLIP_DEV_PORT`); no app server is needed.

## Test Strategy

- Python: `test_clip_data.py` (a recorded game of two random policies, built with the arena's own tape and
  writer: frames, positions, dice, notation, comments, ranges, limits, names, listings, the command) and
  `test_clip_compose.py` (the caption layout: wrapping, fitting, truncating; the palette; a clip composed at
  270 pixels: sizes, times, safe area, animated WebP with its durations, the command).
- TypeScript: `clip-frame.test.ts` (settings, frame parsing, the view, the outlines in the viewer's
  numbering), `ClipBoard.test.tsx` (the real board, named, at its width, with two outlined targets),
  `clip-args.test.ts` (the command line and the manifest).
- Manual: the three clips watched frame by frame (contact sheets); to be watched on a phone by the owner.

## Risks

- **R001.** Playwright's recorder films in real time, so three clips take three minutes of video; `--no-webm`.
- **R002.** A clip is only as good as the comments of the stretch; `--list` shows them before rendering.
