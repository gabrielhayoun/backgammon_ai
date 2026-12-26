r"""Compose the README's two images from its Playwright specs' screenshots (BG-79).

``make readme-assets`` runs the specs of ``frontend/e2e/readme/`` natively in Chromium,
which write their screenshots and two manifests into the git-ignored
``frontend/readme-assets/``. This script turns them into the files the README shows:

- ``docs/assets/readme-demo.webp``: the demo, an animated WebP of 30 seconds at most.
  Each screenshot is scaled to :data:`WIDTH`, gets a caption strip with its words and
  the six steps of the demo, and stays for the time the manifest gives it. There is no
  video encoder: the animation is a slide show of the pictures the real app drew, so
  the same pictures always make the same file.
- ``docs/assets/readme-themes.png``: the strip, one position in the six themes, three by
  two, each with its name.

From the repository's root, after the specs have run::

    uv run python docs/assets/compose.py

Every committed asset stays under :data:`LIMIT`, the size the pre-commit hook allows.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final, TypedDict

from PIL import Image, ImageDraw, ImageFont

ROOT: Final = Path(__file__).resolve().parents[2]
"""The repository's root."""

SOURCE: Final = ROOT / "frontend" / "readme-assets"
"""Where the specs write their screenshots and manifests (git-ignored)."""

OUT: Final = Path(__file__).resolve().parent
"""Where the images go: next to this script."""

WIDTH: Final = 720
"""The demo's width in pixels: the pictures are 864 wide, and GitHub shows about 880."""

QUALITY: Final = 75
"""The WebP quality of the demo, chosen to keep the file under :data:`LIMIT`."""

LIMIT: Final = 500 * 1024
"""The most a committed file may weigh: the pre-commit hook's ``--maxkb=500``."""

LONGEST: Final = 30_000
"""The longest the demo may run, in milliseconds."""

STEPS: Final = 6
"""The demo's steps: landing, match, commentary, theme, arena, replay."""

PAPER: Final = (245, 241, 230)
"""The cream of the app's panels, the strip's background."""

INK: Final = (28, 25, 20)
"""The text of the strip's labels."""

BAND: Final = (22, 36, 28)
"""The caption's band: a dark green that suits every theme the demo shows."""

LIGHT: Final = (245, 241, 230)
"""The caption's text, and the dot of the step shown."""

DONE: Final = (86, 128, 98)
"""The dots of the steps that have been shown."""

BAND_HEIGHT: Final = 40
"""The caption band's height in pixels."""

Font = ImageFont.FreeTypeFont | ImageFont.ImageFont


class Frame(TypedDict):
    """A picture of the demo, as the spec's manifest lists it."""

    file: str
    step: int
    caption: str
    ms: int


class Theme(TypedDict):
    """A theme of the strip, as the spec's manifest lists it."""

    id: str
    name: str
    file: str


class ComposeError(Exception):
    """An image could not be composed."""


def scaled(picture: Image.Image, width: int) -> Image.Image:
    """Return a picture scaled to a width, keeping its proportions.

    :param picture: The picture.
    :param width: The new width in pixels.
    """
    height = round(picture.height * width / picture.width)
    return picture.convert("RGB").resize((width, height), Image.Resampling.LANCZOS)


def captioned(picture: Image.Image, frame: Frame, font: Font) -> Image.Image:
    """Return a picture with its caption band under it.

    :param picture: The scaled screenshot.
    :param frame: What the band says: the step, and the words.
    :param font: The caption's font.
    :raises ComposeError: If the words do not fit beside the steps' dots.
    """
    canvas = Image.new("RGB", (picture.width, picture.height + BAND_HEIGHT), BAND)
    canvas.paste(picture, (0, 0))
    draw = ImageDraw.Draw(canvas)
    radius, gap = 5, 20
    dots = STEPS * gap
    room = picture.width - dots - 3 * radius
    if font.getlength(frame["caption"]) > room - 14:
        msg = f"the caption does not fit: {frame['caption']!r}"
        raise ComposeError(msg)
    middle = picture.height + BAND_HEIGHT // 2
    draw.text((14, middle), frame["caption"], fill=LIGHT, font=font, anchor="lm")
    for index in range(STEPS):
        x = picture.width - dots + index * gap + radius
        box = (x - radius, middle - radius, x + radius, middle + radius)
        if index + 1 == frame["step"]:
            draw.ellipse(box, fill=LIGHT)
        elif index + 1 < frame["step"]:
            draw.ellipse(box, fill=DONE)
        else:
            draw.ellipse(box, outline=DONE, width=1)
    return canvas


def compose_demo(source: Path, out: Path) -> Path:
    """Write the animated demo from the specs' screenshots and manifest.

    :param source: The folder that holds ``demo/frames.json`` and the screenshots.
    :param out: The file to write: an animated WebP.
    :return: The file written.
    :raises ComposeError: If the demo is too long, or the file too heavy.
    """
    folder = source / "demo"
    frames: list[Frame] = json.loads((folder / "frames.json").read_text("utf-8"))
    total = sum(frame["ms"] for frame in frames)
    if total > LONGEST:
        msg = f"the demo lasts {total / 1000:.1f} s: more than {LONGEST // 1000} s"
        raise ComposeError(msg)
    font = ImageFont.load_default(size=15)
    pictures = [
        captioned(scaled(Image.open(folder / frame["file"]), WIDTH), frame, font)
        for frame in frames
    ]
    pictures[0].save(
        out,
        format="WEBP",
        save_all=True,
        append_images=pictures[1:],
        duration=[frame["ms"] for frame in frames],
        loop=0,
        quality=QUALITY,
        method=6,
    )
    return checked(out, f"{len(frames)} frames, {total / 1000:.1f} s")


def compose_themes(source: Path, out: Path) -> Path:
    """Write the strip: the six themes' boards, three by two, each with its name.

    :param source: The folder that holds ``themes/themes.json`` and the screenshots.
    :param out: The file to write: a PNG.
    :return: The file written.
    :raises ComposeError: If the file is too heavy.
    """
    folder = source / "themes"
    themes: list[Theme] = json.loads((folder / "themes.json").read_text("utf-8"))
    columns, board, margin, label = 3, 270, 18, 30
    first = Image.open(folder / themes[0]["file"])
    height = round(first.height * board / first.width)
    rows = -(-len(themes) // columns)
    canvas = Image.new(
        "RGB",
        (columns * board + (columns + 1) * margin, rows * (height + label) + margin),
        PAPER,
    )
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=16)
    for index, theme in enumerate(themes):
        left = margin + (index % columns) * (board + margin)
        top = margin + (index // columns) * (height + label)
        canvas.paste(scaled(Image.open(folder / theme["file"]), board), (left, top))
        draw.text(
            (left + board // 2, top + height + label // 2 - 2),
            theme["name"],
            fill=INK,
            font=font,
            anchor="mm",
        )
    canvas.save(out, format="PNG", optimize=True)
    return checked(out, f"{len(themes)} themes")


def checked(out: Path, what: str) -> Path:
    """Check that an image is small enough to commit, and say what was written.

    :param out: The file.
    :param what: What it holds, for the line printed.
    :raises ComposeError: If it weighs more than :data:`LIMIT`.
    """
    size = out.stat().st_size
    if size > LIMIT:
        msg = f"{out.name} weighs {size // 1024} KB: more than {LIMIT // 1024} KB"
        raise ComposeError(msg)
    print(f"wrote {out.relative_to(ROOT)}: {what}, {size / 1024:.0f} KB")
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Compose the two images; the exit status is 0, or 2 when one cannot be made."""
    parser = argparse.ArgumentParser(description="Compose the README's images.")
    parser.add_argument("--source", type=Path, default=SOURCE, help="the specs' output")
    parser.add_argument("--out", type=Path, default=OUT, help="where the images go")
    arguments = parser.parse_args(argv)
    try:
        compose_demo(arguments.source, arguments.out / "readme-demo.webp")
        compose_themes(arguments.source, arguments.out / "readme-themes.png")
    except (ComposeError, OSError, ValueError) as error:
        print(f"compose: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
