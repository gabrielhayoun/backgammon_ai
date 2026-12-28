r"""Compose a clip's pictures into a vertical video, 1080 x 1920 (BG-89).

A clip lasts 60 seconds at most. ``make clip`` has three steps, and this is the last.
``clip_data.py`` turns a recorded game into frames; a Playwright spec draws each
position on the app's real board, in muted headless Chromium (``frontend/e2e/clip/``);
and this script lays each board picture out with its words: a title card, the names and
the pip counts, the roll and the play, the model's comment as a caption, and an end card
with the result.

From the repository's root, after the spec has run::

    uv run python backend/ai/scripts/compose_clip.py CLIP.json --boards DIR --out DIR

``--boards`` holds what the spec wrote (``boards.json``, the picture of each frame, and
``theme.json``, the colours of the theme the board wears). ``--out`` receives the clip:

- ``NAME.webp``: the animated WebP, which needs no encoder;
- ``poster.png``: the frame that stays longest, to choose as a cover;
- ``frames/``, ``timeline.json`` and ``player.html``: the pictures, how long each stays,
  and a page that shows them in time, which ``make clip`` records to a WebM with
  Playwright's own video recorder.

Every length is in 1080 pixel units and scales with ``--width``, so a test can compose
at a quarter of the size. The words stay inside the safe area of a phone: the platforms
cover the top 100 and the bottom 230 pixels of a short video.
"""

import argparse
import json
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Final, cast

from clip_data import END_MS, MAX_MS, TITLE_MS, ClipData, Frame
from PIL import Image, ImageDraw, ImageFont

__all__ = [
    "BASE_HEIGHT",
    "BASE_WIDTH",
    "Caption",
    "ComposeError",
    "Palette",
    "compose",
    "fit_caption",
    "main",
    "wrap",
]

BASE_WIDTH: Final = 1080
"""The clip's width in pixels, which every length is given in."""

BASE_HEIGHT: Final = 1920
"""The clip's height: 9:16."""

WEBP_QUALITY: Final = 72
"""The animated WebP's quality: flat colours, so a modest one stays sharp."""

CAPTION_SIZES: Final = (62, 56, 50, 45, 41, 37)
"""The sizes a caption may be set in, largest first, in 1080 pixel units."""

LINE_SPACING: Final = 1.3
"""A caption's line height as a multiple of its font size."""

Font = ImageFont.FreeTypeFont | ImageFont.ImageFont
type Colour = tuple[int, int, int]


class ComposeError(Exception):
    """A clip cannot be composed; the message says why."""


@dataclass(frozen=True, slots=True)
class Palette:
    """The colours of a clip, from the theme the board wears.

    :param top: The background's top.
    :param bottom: The background's bottom.
    :param surface: The panels'.
    :param text: The words'.
    :param muted: The quiet words'.
    :param accent: The caption's speaker and the hook.
    :param white: White's checkers.
    :param black: Black's checkers.
    """

    top: Colour
    bottom: Colour
    surface: Colour
    text: Colour
    muted: Colour
    accent: Colour
    white: Colour
    black: Colour

    def of(self, side: str) -> Colour:
        """Return a side's checker colour."""
        return self.white if side == "white" else self.black

    @classmethod
    def from_theme(cls, theme: Mapping[str, object]) -> "Palette":
        """Read the palette from the theme's JSON, as ``theme.json`` holds it.

        :param theme: ``{"background": [top, bottom], "ui": {...}, "checkers": {...}}``
            with colours as ``#rrggbb``.
        :raises ComposeError: If a colour is missing or malformed.
        """
        try:
            background = cast(list[str], theme["background"])
            ui = cast(dict[str, str], theme["ui"])
            checkers = cast(dict[str, str], theme["checkers"])
            return cls(
                top=_rgb(background[0]),
                bottom=_rgb(background[-1]),
                surface=_rgb(ui["surface"]),
                text=_rgb(ui["text"]),
                muted=_rgb(ui["textMuted"]),
                accent=_rgb(ui["accent"]),
                white=_rgb(checkers["white"]),
                black=_rgb(checkers["black"]),
            )
        except (KeyError, IndexError, TypeError, ValueError) as error:
            msg = f"theme.json does not hold the colours of a clip: {error!r}"
            raise ComposeError(msg) from error


def _rgb(text: str) -> Colour:
    """Read ``#rrggbb``."""
    if len(text) != 7 or text[0] != "#":  # noqa: PLR2004
        msg = f"{text!r} is not a #rrggbb colour"
        raise ValueError(msg)
    return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)


MIDNIGHT: Final = Palette(
    top=(11, 16, 32),
    bottom=(27, 42, 74),
    surface=(22, 27, 46),
    text=(232, 236, 246),
    muted=(169, 179, 204),
    accent=(122, 162, 255),
    white=(233, 237, 247),
    black=(180, 83, 9),
)
"""The Midnight preset's colours: the palette when no ``theme.json`` is given."""


@cache
def font(size: int) -> Font:
    """Return the font at a size in pixels: Pillow's bundled sans-serif."""
    return ImageFont.load_default(size=max(8, size))


def wrap(text: str, face: Font, max_width: float) -> list[str]:
    """Break a text into lines no wider than ``max_width``, at the spaces.

    A word wider than the line is cut where it no longer fits.

    :param text: The words; any run of whitespace is one space.
    :param face: The font that measures them.
    :param max_width: The line's width in pixels.
    :return: The lines; none for a text with no words.
    """
    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = word if not line else f"{line} {word}"
        if face.getlength(candidate) <= max_width:
            line = candidate
            continue
        if line:
            lines.append(line)
        while face.getlength(word) > max_width and len(word) > 1:
            cut = max(1, _fitting(word, face, max_width))
            lines.append(word[:cut])
            word = word[cut:]  # noqa: PLW2901 (the rest of the word is what is left)
        line = word
    if line:
        lines.append(line)
    return lines


def _fitting(word: str, face: Font, max_width: float) -> int:
    """Return how many characters of a word fit in the width."""
    count = len(word)
    while count > 1 and face.getlength(word[:count]) > max_width:
        count -= 1
    return count


@dataclass(frozen=True, slots=True)
class Caption:
    """A caption set to fit its box.

    :param size: The font size in pixels.
    :param lines: The lines, the last ending in an ellipsis when the text was cut.
    :param truncated: Whether the text did not fit at the smallest size.
    """

    size: int
    lines: tuple[str, ...]
    truncated: bool


def fit_caption(  # noqa: PLR0913 (a box and the sizes it may be set in)
    text: str,
    *,
    max_width: float,
    max_height: float,
    sizes: Sequence[int],
    face: Callable[[int], Font] = font,
    spacing: float = LINE_SPACING,
) -> Caption:
    """Set a text in the largest size that fits a box, cutting it only as a last resort.

    :param text: The caption.
    :param max_width: The box's width in pixels.
    :param max_height: The box's height in pixels.
    :param sizes: The font sizes allowed, largest first.
    :param face: Gives the font of a size.
    :param spacing: The line height as a multiple of the size.
    :return: The caption at the first size whose lines fit; at the smallest, the lines
        that fit, the last ending in ``…``.
    :raises ComposeError: If no size is given.
    """
    if not sizes:
        msg = "a caption needs at least one font size"
        raise ComposeError(msg)
    for size in sizes:
        lines = wrap(text, face(size), max_width)
        if len(lines) <= _room(size, max_height, spacing):
            return Caption(size=size, lines=tuple(lines), truncated=False)
    smallest = sizes[-1]
    kept = wrap(text, face(smallest), max_width)[: _room(smallest, max_height, spacing)]
    last = kept[-1] if kept else ""
    while last and face(smallest).getlength(f"{last}…") > max_width:
        last = last[:-1].rstrip()
    return Caption(size=smallest, lines=(*kept[:-1], f"{last}…"), truncated=True)


def _room(size: int, max_height: float, spacing: float) -> int:
    """Return how many lines of a size fit a height: at least one."""
    return max(1, int(max_height // (size * spacing)))


class Canvas:
    """One picture of the clip, with the drawing helpers that scale to its width."""

    def __init__(self, width: int, palette: Palette) -> None:
        """Start a picture of ``width`` with the palette's background gradient."""
        self.scale = width / BASE_WIDTH
        self.palette = palette
        self.image = Image.new("RGB", (width, round(BASE_HEIGHT * self.scale)))
        self._gradient()
        self.draw = ImageDraw.Draw(self.image)

    def px(self, length: float) -> int:
        """Return a length in 1080 pixel units as pixels of this picture."""
        return round(length * self.scale)

    @property
    def width(self) -> int:
        """The picture's width in pixels."""
        return self.image.width

    def _gradient(self) -> None:
        """Paint the background: the theme's two colours, top to bottom."""
        top, bottom = self.palette.top, self.palette.bottom
        column = Image.new("RGB", (1, self.image.height))
        last = max(1, self.image.height - 1)
        column.putdata(
            [
                tuple(
                    round(a + (b - a) * y / last)
                    for a, b in zip(top, bottom, strict=True)
                )
                for y in range(self.image.height)
            ]
        )
        self.image.paste(column.resize(self.image.size))

    def text(  # noqa: PLR0913 (a text, where, how big and in what colour)
        self,
        at: tuple[float, float],
        text: str,
        *,
        size: int,
        fill: Colour,
        anchor: str = "la",
        bold: bool = False,
    ) -> None:
        """Write a text; ``at`` and ``size`` are in 1080 pixel units."""
        pixels = self.px(size)
        stroke = round(pixels / 50) if bold and pixels >= 40 else 0  # noqa: PLR2004
        self.draw.text(
            (self.px(at[0]), self.px(at[1])),
            text,
            font=font(pixels),
            fill=fill,
            anchor=anchor,
            stroke_width=stroke,
            stroke_fill=fill,
        )

    def lines(  # noqa: PLR0913 (a block of lines: where, in what size and colour)
        self,
        lines: Sequence[str],
        *,
        centre: float,
        top: float,
        size: int,
        fill: Colour,
        bold: bool = False,
    ) -> float:
        """Write centred lines under each other; return where the next would start."""
        step = size * LINE_SPACING
        for index, line in enumerate(lines):
            self.text(
                (centre, top + index * step),
                line,
                size=size,
                fill=fill,
                anchor="ma",
                bold=bold,
            )
        return top + len(lines) * step

    def wrapped(  # noqa: PLR0913 (a block of words: where, how wide and how big)
        self,
        text: str,
        *,
        centre: float,
        top: float,
        size: int,
        fill: Colour,
        max_width: float = 920,
        bold: bool = False,
    ) -> float:
        """Wrap a text to a width and write it centred; return where the next starts."""
        lines = wrap(text, font(self.px(size)), self.px(max_width))
        return self.lines(
            lines, centre=centre, top=top, size=size, fill=fill, bold=bold
        )

    def dot(self, centre: tuple[float, float], radius: float, fill: Colour) -> None:
        """Draw a checker's colour: a disc with a dark edge."""
        x, y, r = self.px(centre[0]), self.px(centre[1]), self.px(radius)
        self.draw.ellipse(
            (x - r, y - r, x + r, y + r),
            fill=fill,
            outline=self.palette.top,
            width=max(1, self.px(3)),
        )


MARGIN: Final = 60
"""The space at the sides of the words, in 1080 pixel units."""

CAPTION_BOTTOM: Final = 1670
"""The lowest the caption's panel may reach: the platforms' own controls stay clear."""


def _names(clip: ClipData) -> dict[str, str]:
    """Return each side's name."""
    return {side: clip["players"][side]["name"] for side in ("white", "black")}


def _named(canvas: Canvas, top: float, side: str, name: str) -> float:
    """Write a player's name, big and centred, with their checker colour beside it.

    :return: Where the next line would start.
    """
    size = 88
    lines = wrap(name, font(canvas.px(size)), canvas.px(800))
    widest = max(font(canvas.px(size)).getlength(line) for line in lines)
    canvas.dot(
        (BASE_WIDTH / 2 - widest / canvas.scale / 2 - 55, top + size * 0.62),
        34,
        canvas.palette.of(side),
    )
    return canvas.lines(
        lines,
        centre=BASE_WIDTH / 2,
        top=top,
        size=size,
        fill=canvas.palette.text,
        bold=True,
    )


def title_card(clip: ClipData, width: int, palette: Palette) -> Image.Image:
    """Compose the title card: the players, and the line that says why to watch.

    :param clip: The clip's data.
    :param width: The picture's width in pixels.
    :param palette: The colours.
    """
    canvas = Canvas(width, palette)
    names = _names(clip)
    centre = BASE_WIDTH / 2
    canvas.text(
        (centre, 250),
        "BACKGAMMON AI  ·  A RECORDED GAME",
        size=40,
        fill=palette.muted,
        anchor="ma",
    )
    top = 520.0
    for index, side in enumerate(("white", "black")):
        if index:
            canvas.text((centre, top), "vs", size=64, fill=palette.muted, anchor="ma")
            top += 130
        top = _named(canvas, top, side, names[side])
        top += 40
    hook = clip["hook"]
    if hook:
        canvas.wrapped(
            hook, centre=centre, top=1100, size=64, fill=palette.accent, bold=True
        )
    source = clip["source"]
    first, last = source["steps"]
    canvas.text(
        (centre, 1560),
        f"Game {source['game']}  ·  steps {first}-{last}",
        size=40,
        fill=palette.muted,
        anchor="ma",
    )
    return canvas.image


def _plate(  # noqa: PLR0913 (a plate: where, whose, and whether it is on roll)
    canvas: Canvas,
    top: float,
    side: str,
    name: str,
    pips: int,
    *,
    active: bool,
) -> None:
    """Draw a player's plate: their checker colour, name and pip count."""
    palette = canvas.palette
    fill = palette.text if active else palette.muted
    middle = top + 50
    canvas.dot((MARGIN + 28, middle), 24, palette.of(side))
    canvas.text(
        (MARGIN + 80, middle), name, size=54, fill=fill, anchor="lm", bold=active
    )
    canvas.text(
        (BASE_WIDTH - MARGIN, middle),
        f"pips {pips}",
        size=44,
        fill=palette.muted,
        anchor="rm",
    )


def _roll_line(frame: Frame, names: dict[str, str]) -> str:
    """Return the line under the board: the roll, and what was played with it."""
    dice, notation = frame["dice"], frame["notation"]
    if frame["kind"] == "start" or dice is None:
        return "The position"
    first, second = dice["values"]
    roll = f"{first}-{second}"
    if frame["kind"] == "roll":
        return f"{names[dice['roller']]} rolls {roll}"
    if frame["kind"] == "pass":
        return f"{roll}: no legal move"
    return f"{roll}   {notation}"


def play_card(
    clip: ClipData, frame: Frame, board: Image.Image, width: int, palette: Palette
) -> Image.Image:
    """Compose one picture of the play: the board, the names, the roll and the caption.

    :param clip: The clip's data.
    :param frame: The frame to draw.
    :param board: The board's picture, as wide as the clip.
    :param width: The picture's width in pixels.
    :param palette: The colours.
    """
    canvas = Canvas(width, palette)
    names = _names(clip)
    viewer = clip["viewer"]
    other = "black" if viewer == "white" else "white"
    board_top = canvas.px(250)
    canvas.image.paste(
        board.convert("RGB").resize((width, board.height)), (0, board_top)
    )
    for side, top in ((other, 120), (viewer, 250 + board.height / canvas.scale + 10)):
        _plate(
            canvas,
            top,
            side,
            names[side],
            frame["pips"][side],
            active=frame["side"] == side,
        )
    line_top = 250 + board.height / canvas.scale + 150
    canvas.text(
        (BASE_WIDTH / 2, line_top),
        _roll_line(frame, names),
        size=60,
        fill=palette.text,
        anchor="ma",
        bold=True,
    )
    if frame["comment"]:
        _caption(canvas, frame, line_top + 100)
    return canvas.image


def _caption(canvas: Canvas, frame: Frame, top: float) -> None:
    """Draw the model's comment in a panel under the roll, as large as it can be set.

    The panel is as tall as its words, down to :data:`CAPTION_BOTTOM` at most.
    """
    palette = canvas.palette
    pad = 36
    header = 38
    text_top = top + 26 + header * LINE_SPACING + 8
    caption = fit_caption(
        str(frame["comment"]),
        max_width=(BASE_WIDTH - 2 * MARGIN - 2 * pad) * canvas.scale,
        max_height=(CAPTION_BOTTOM - text_top - pad) * canvas.scale,
        sizes=[canvas.px(size) for size in CAPTION_SIZES],
        face=font,
    )
    step = caption.size * LINE_SPACING
    bottom = text_top + len(caption.lines) * step / canvas.scale + pad
    canvas.draw.rounded_rectangle(
        [canvas.px(value) for value in (MARGIN, top, BASE_WIDTH - MARGIN, bottom)],
        radius=canvas.px(36),
        fill=palette.surface,
        outline=palette.accent,
        width=2,
    )
    canvas.text(
        (MARGIN + pad, top + 26),
        f"{frame['speaker']} says",
        size=header,
        fill=palette.accent,
        bold=True,
    )
    for index, line in enumerate(caption.lines):
        canvas.draw.text(
            (canvas.px(MARGIN + pad), canvas.px(text_top) + round(index * step)),
            line,
            font=font(caption.size),
            fill=palette.text,
        )


_LEVELS: Final = {
    "single": "a single game",
    "gammon": "a gammon",
    "backgammon": "a backgammon",
}


def end_card(clip: ClipData, width: int, palette: Palette) -> Image.Image:
    """Compose the end card: who won, and how.

    A clip that stops before the end of the game says that the game went on.

    :param clip: The clip's data.
    :param width: The picture's width in pixels.
    :param palette: The colours.
    """
    canvas = Canvas(width, palette)
    names = _names(clip)
    centre = BASE_WIDTH / 2
    result = clip["result"]
    canvas.text((centre, 250), "THE RESULT", size=40, fill=palette.muted, anchor="ma")
    top = 520.0
    if result is None:
        canvas.wrapped(
            "The game was not finished",
            centre=centre,
            top=top,
            size=76,
            fill=palette.text,
        )
        return canvas.image
    if not clip["complete"]:
        top = canvas.wrapped(
            "The game went on, and", centre=centre, top=top, size=56, fill=palette.muted
        )
        top += 30
    canvas.dot((centre, top + 40), 40, palette.of(result["winner"]))
    top = canvas.wrapped(
        names[result["winner"]],
        centre=centre,
        top=top + 110,
        size=92,
        fill=palette.text,
        bold=True,
    )
    points = result["points"]
    canvas.wrapped(
        f"won {_LEVELS.get(result['level'], result['level'])}, "
        f"{points} point{'s' if points != 1 else ''}",
        centre=centre,
        top=top + 30,
        size=56,
        fill=palette.accent,
    )
    canvas.wrapped(
        "Every roll, play and comment is in the record.",
        centre=centre,
        top=1500,
        size=40,
        fill=palette.muted,
    )
    return canvas.image


@dataclass(frozen=True, slots=True)
class Timed:
    """A composed picture and how long it stays, in milliseconds."""

    image: Image.Image
    ms: int


def compose(
    clip: ClipData,
    boards: Sequence[Image.Image],
    *,
    width: int = BASE_WIDTH,
    palette: Palette = MIDNIGHT,
) -> list[Timed]:
    """Lay out every picture of a clip: the title card, the frames, the end card.

    :param clip: The clip's data.
    :param boards: The board's picture of each frame, in the frames' order.
    :param width: The clip's width in pixels; the height is 16/9 of it.
    :param palette: The colours.
    :return: The pictures with their times.
    :raises ComposeError: If there is not a board for each frame, or the clip is longer
        than :data:`~clip_data.MAX_MS`.
    """
    frames = clip["frames"]
    if len(boards) != len(frames):
        msg = f"the clip has {len(frames)} frames but {len(boards)} board pictures"
        raise ComposeError(msg)
    total = TITLE_MS + sum(frame["ms"] for frame in frames) + END_MS
    if total > MAX_MS:
        msg = f"the clip lasts {total / 1000:.1f} s: more than {MAX_MS / 1000:.0f} s"
        raise ComposeError(msg)
    pictures = [Timed(title_card(clip, width, palette), TITLE_MS)]
    pictures.extend(
        Timed(play_card(clip, frame, board, width, palette), frame["ms"])
        for frame, board in zip(frames, boards, strict=True)
    )
    pictures.append(Timed(end_card(clip, width, palette), END_MS))
    return pictures


def write_webp(pictures: Sequence[Timed], out: Path) -> Path:
    """Write the pictures as an animated WebP that loops.

    :param pictures: The pictures, in order.
    :param out: The file.
    """
    first, *rest = pictures
    first.image.save(
        out,
        format="WEBP",
        save_all=True,
        append_images=[picture.image for picture in rest],
        duration=[picture.ms for picture in pictures],
        loop=0,
        quality=WEBP_QUALITY,
        method=4,
    )
    return out


_PLAYER: Final = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <title>Clip player</title>
    <style>
      html, body {{ margin: 0; height: 100%; background: #000; overflow: hidden; }}
      img {{ width: 100vw; height: 100vh; object-fit: contain; display: block; }}
    </style>
  </head>
  <body>
    <img id="picture" alt="" />
    <script>
      const timeline = {timeline};
      const picture = document.getElementById("picture");
      const loaded = timeline.map((entry) => {{
        const image = new Image();
        image.src = entry.file;
        return image.decode();
      }});
      Promise.all(loaded).then(() => {{
        let index = 0;
        const next = () => {{
          if (index >= timeline.length) {{
            document.body.dataset.done = "true";
            return;
          }}
          const entry = timeline[index];
          index += 1;
          picture.src = entry.file;
          setTimeout(next, entry.ms);
        }};
        document.body.dataset.ready = "true";
        next();
      }});
    </script>
  </body>
</html>
"""


def write_outputs(pictures: Sequence[Timed], out: Path, name: str) -> Path:
    """Write the clip's files into a folder.

    :param pictures: The composed pictures.
    :param out: The folder, made if it is missing.
    :param name: The clip's name: its WebP is ``NAME.webp``.
    :return: The animated WebP.
    """
    frames = out / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    timeline: list[dict[str, object]] = []
    for index, picture in enumerate(pictures):
        file = f"frames/{index:04d}.png"
        picture.image.save(out / file, optimize=False)
        timeline.append({"file": file, "ms": picture.ms})
    (out / "timeline.json").write_text(json.dumps(timeline) + "\n", encoding="utf-8")
    (out / "player.html").write_text(
        _PLAYER.format(timeline=json.dumps(timeline)), encoding="utf-8"
    )
    # The cover: the picture that stays longest between the cards, which has a comment.
    cover = max(pictures[1:-1] or pictures, key=lambda picture: picture.ms)
    cover.image.save(out / "poster.png")
    return write_webp(pictures, out / f"{name}.webp")


def read_boards(folder: Path, count: int) -> tuple[list[Image.Image], Palette]:
    """Read what the spec wrote: the board of each frame, and the theme's colours.

    :param folder: The spec's folder: ``boards.json``, the pictures and ``theme.json``.
    :param count: How many frames the clip has.
    :raises ComposeError: If the spec's output is missing or does not fit the clip.
    """
    try:
        names = cast(list[str], json.loads((folder / "boards.json").read_text("utf-8")))
        theme = cast(
            dict[str, object], json.loads((folder / "theme.json").read_text("utf-8"))
        )
        boards = [Image.open(folder / file).convert("RGB") for file in names]
    except (OSError, ValueError) as error:
        msg = f"cannot read the board pictures in {folder}: {error}"
        raise ComposeError(msg) from error
    if len(boards) != count:
        msg = f"{folder} holds {len(boards)} pictures for {count} frames"
        raise ComposeError(msg)
    return boards, Palette.from_theme(theme)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command; the exit status is 0, or 2 when the clip cannot be composed."""
    parser = argparse.ArgumentParser(
        prog="compose_clip", description="Compose a clip's pictures into a video."
    )
    parser.add_argument("clip", type=Path, help="the clip's data (clip_data.py's JSON)")
    parser.add_argument("--boards", type=Path, required=True, help="the spec's output")
    parser.add_argument("--out", type=Path, required=True, help="where the clip goes")
    parser.add_argument("--width", type=int, default=BASE_WIDTH, help="1080 by default")
    parser.add_argument("--name", help="the clip's name; the clip's file name's stem")
    arguments = parser.parse_args(argv)
    try:
        clip = cast(ClipData, json.loads(arguments.clip.read_text("utf-8")))
        boards, palette = read_boards(arguments.boards, len(clip["frames"]))
        pictures = compose(clip, boards, width=arguments.width, palette=palette)
        name = arguments.name or arguments.out.name
        webp = write_outputs(pictures, arguments.out, name)
    except (ComposeError, OSError, ValueError, KeyError) as error:
        print(f"compose_clip: {error}", file=sys.stderr)
        return 2
    seconds = sum(picture.ms for picture in pictures) / 1000
    print(
        f"wrote {webp}: {len(pictures)} pictures, {seconds:.1f} s, "
        f"{webp.stat().st_size // 1024} KB"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
