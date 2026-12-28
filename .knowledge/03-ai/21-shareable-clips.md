# Shareable Clips

The tournament's games are recorded roll by roll, with every comment the models made (`16-llm-players.md`, `17-llm-tournament.md`). BG-89 turns a game, or a stretch of one, into a short vertical video that is made to be posted on TikTok or a similar app: the board plays each move, and the model's comment is a caption. The tool never uploads or posts anything; the owner does, and chooses what.

## What a clip is

- **Format.** 1080 × 1920 (9:16), 60 seconds at most, legible on a phone: names at 54 px, the roll and the play at 60 px, a comment at 37 to 62 px (the largest size that fits its box). The words keep out of the top 100 and bottom 230 pixels, which the apps cover with their own controls.
- **Title card** (3 s): the two players, with the colour of their checkers, and a hook line that says why to watch.
- **The board** (the app's real `Board`, in the Midnight theme): the position before the first roll; then, for each step, the dice rolled (on the roller's half, as in the game), and a picture after every checker move, with the two points of the move outlined. A hit shows the checker on the bar. A roll that cannot be played says so. The player on roll is bright, and both show their pip count.
- **Caption.** The model's comment appears in a panel under the roll from its first move, and stays long enough to be read (1.8 s and 55 ms a character, 9 s at most). A bot that does not comment, TD-Gammon or `random`, shows only its play. The notation is the mover's own: `8/2*` is a move from the mover's 8-point to its 2-point, `*` a hit.
- **End card** (4 s): who won, and by how much. A clip that stops before the end of the game says "The game went on, and ..." and gives the real result.
- **The cube.** The recorded games are cubeless, so the board shows the cube in the middle at its starting face, `64`.
- **Files**, in `frontend/clips/<name>/` (git-ignored: the files are large and the pre-commit hook refuses more than 500 KB): `<name>.webp` (animated WebP, about 0.4 MB), `<name>.webm` (VP9, 720 × 1280, about 0.8 Mbit/s), `poster.png` (the picture that stays longest, to choose as a cover), `frames/`, `clip.json`.

## How to make one

```bash
make clip RECORD=<record.jsonl.gz> GAME=<index> [MOVES=a-b] [VIEWER=white|black] [HOOK="..."] [NAME=...]
make clip ID=double-hit            # a candidate of the manifest below (ID="a b" for several)
make clips                         # every candidate; ARGS="--no-webm" skips the videos
make clip-smoke                    # a short clip at 270 pixels, to see the pipeline work (20 s)
```

Find the game and the steps in the record:

```bash
uv run python backend/ai/scripts/clip_data.py RECORD --list              # the games of a file
uv run python backend/ai/scripts/clip_data.py RECORD --game 15 --list    # its steps: number, roll, play, comment
```

`GAME` is the game's index in the record, the `#n` of the tournament report, and `MOVES` a range of its steps, numbered as the report numbers them. Start on a roll and end on a play. A clip over 60 seconds is refused with the number of steps to cut. The `--width 540` option (through `ARGS`) renders at a lower resolution. The command needs no Docker, no key and no model, and uses ports 3189 (`CLIP_DEV_PORT`) only.

What `make clip` does (`frontend/scripts/clip.ts`):

1. `backend/ai/scripts/clip_data.py` reads the record with the engine (`walk_session`) and applies every move of every play (`apply_move`), so no position is worked out twice; it writes the frames, with their dice, moves, notation, comments and times, as JSON.
2. The Vite dev server draws each frame on `dev/clip.html`, the real `Board` at 1080 px, and `e2e/clip/boards.spec.ts` takes a picture of it in muted headless Chromium, with the sound preference off (BG-85). Frames that draw the same thing share a picture.
3. `backend/ai/scripts/compose_clip.py` (Pillow) lays out every picture and writes the animated WebP.
4. `e2e/clip/video.spec.ts` films the composed pictures with Playwright's own video recorder, in real time, to the WebM. The recorder uses the small ffmpeg that Playwright keeps with its browsers; nothing is installed globally.

## Posting

The platforms prefer MP4 and WebM is accepted by few. Converting needs ffmpeg, a global install, which is the owner's decision (`brew install ffmpeg`). Once it is installed:

```bash
ffmpeg -i frontend/clips/closeout/closeout.webm -c:v libx264 -pix_fmt yuv420p -crf 20 -movflags +faststart closeout.mp4
```

The command was not run when this page was written: ffmpeg is not installed here, and the WebM is the format the tool makes. Watch the clip on a phone before posting it, and check it for anything private: a recorded game holds the models' comments and nothing else, and no name, key or address.

## Candidates

Five stretches of the recorded games, with the reason for each. They are in `.knowledge/03-ai/extras/shareable-clips/clips.json`, which `make clip ID=...` and `make clips` read; the three marked below were rendered when this page was written. The record paths are under `.knowledge/03-ai/extras/llm-tournament-2026-12/records/`.

| Id | Record, game, steps | Why it is striking | Command |
|---|---|---|---|
| `double-hit` (rendered) | `h2-haiku-opus`, game 2, steps 39-48 | The report's blunder: with 6-1 Opus plays `8/2* 5/4*` and shouts "Double hit!", 1,207 millipoints worse than the best play. Haiku enters both checkers with hits, and Opus dances. | `make clip ID=double-hit` |
| `good-play` | `s0-calibration`, game 0, steps 19-24 | The report's good play: `20/18* 6/5` against `random` is the judge's best, and the comment names both things it does. Two more hits follow. | `make clip ID=good-play` |
| `closeout` (rendered) | `b6-opus-td1`, game 15, steps 231-241 | A comeback and the best line: after being as much as 186 pips behind, Opus closes its board on two TD-Gammon checkers, writes "Boxcars!" and "Good luck getting in!", and TD-Gammon dances three times. | `make clip ID=closeout` |
| `td-backgammon` (rendered) | `b6-opus-td1`, game 10, steps 80-91 | A TD-Gammon win over Opus, and a backgammon (3 points). Opus hopes for "a last-chance shot", then writes "Well played, you've got this one wrapped up." | `make clip ID=td-backgammon` |
| `late-shot` | `f1-fable-td1`, game 2, steps 135-143 | A swing: Fable holds two anchors for eleven turns, waiting for a shot, then hits the last straggler and builds a prime. It wins. | `make clip ID=late-shot` |

The same clip from a record, without the manifest, for the first one:

```bash
make clip RECORD=.knowledge/03-ai/extras/llm-tournament-2026-12/records/h2-haiku-opus/claude-haiku-5-5-vs-claude-opus-5-5-001.jsonl.gz \
  GAME=2 MOVES=39-48 VIEWER=black NAME=double-hit HOOK="Opus hits two checkers at once. The judge calls it a blunder."
```

Other records work the same, including the strategy experiment's (`llm-strategy-2026-12/records/`, BG-86) and any `--record` folder of a new run.

## What it does not do

- **No real motion.** Each checker move is a picture, with its two points outlined; the board's own hop animation is not filmed, because the pictures are composed with Pillow. A play is as many pictures as it has checker moves.
- **No sound and no music.** A platform's own library is the owner's choice.
- **No upload.** Nothing here reaches a network, and no key is read.
- **Fonts.** Pillow's bundled sans-serif is the only font: it needs no install, and every machine makes the same pictures.
