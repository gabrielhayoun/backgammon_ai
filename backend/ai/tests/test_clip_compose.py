"""The clip composer (BG-89): the caption layout, and a clip composed at low size."""

import json
from pathlib import Path

import compose_clip
import pytest
from clip_data import END_MS, TITLE_MS, ClipData, Frame
from PIL import Image

WIDTH = 270
"""A quarter of the real width: the same layout, a sixteenth of the pixels."""

COMMENT = "Double hit! Two of yours go to the bar while I try to close you out."
LONG_COMMENT = " ".join(["Hitting loose on the bar point to gain a tempo"] * 12)
BOARD_HEIGHT = 200


def frame(kind: str, ms: int, comment: str | None = None) -> Frame:
    """Return a frame of a clip: a start, a roll, a move or a pass."""
    counts = [0] * 26
    counts[6] = 15
    return {
        "kind": kind,  # type: ignore[typeddict-item]
        "step": 3,
        "side": None if kind == "start" else "black",
        "position": {"white": counts, "black": counts},
        "pips": {"white": 90, "black": 87},
        "dice": None if kind == "start" else {"roller": "black", "values": [6, 1]},
        "move": None,
        "notation": "8/2* 5/4*" if kind == "move" else None,
        "comment": comment,
        "speaker": "Claude Opus 5.5" if comment else None,
        "ms": ms,
    }


def make_clip(
    frames: list[Frame], *, complete: bool = True, hook: str | None = "Two on the bar"
) -> ClipData:
    """Return the data of a clip of the given frames."""
    return {
        "format": 1,
        "title": "Claude Opus 5.5 vs TD-Gammon 1-ply",
        "hook": hook,
        "players": {
            "white": {"bot": "td-1ply", "name": "TD-Gammon 1-ply"},
            "black": {"bot": "claude-opus-5-5", "name": "Claude Opus 5.5"},
        },
        "viewer": "black",
        "result": {"winner": "black", "level": "gammon", "points": 2},
        "complete": complete,
        "source": {"record": "r.jsonl.gz", "game": 2, "steps": [38, 45]},
        "frames": frames,
        "duration_ms": TITLE_MS + sum(f["ms"] for f in frames) + END_MS,
    }


def board(width: int = WIDTH) -> Image.Image:
    """Return a stand-in for the spec's picture of the board."""
    return Image.new("RGB", (width, BOARD_HEIGHT), (90, 40, 140))


CLIP = make_clip(
    [
        frame("start", 1400),
        frame("roll", 1000),
        frame("move", 3000, COMMENT),
        frame("pass", 1700),
    ]
)


# --- the caption's layout


def face(size: int) -> compose_clip.Font:
    """Return the font of a size, as the composer sets its words."""
    return compose_clip.font(size)


def test_a_text_is_wrapped_at_its_spaces_and_no_line_is_wider_than_the_box() -> None:
    lines = compose_clip.wrap(COMMENT, face(30), 300)

    assert len(lines) > 1
    assert " ".join(lines) == COMMENT
    assert all(face(30).getlength(line) <= 300 for line in lines)


def test_a_word_wider_than_the_box_is_cut_where_it_stops_fitting() -> None:
    lines = compose_clip.wrap("a " + "w" * 60 + " b", face(30), 200)

    assert "".join(lines).replace(" ", "") == "a" + "w" * 60 + "b"
    assert all(face(30).getlength(line) <= 200 for line in lines)


def test_whitespace_runs_are_one_space_and_no_words_make_no_lines() -> None:
    assert compose_clip.wrap("  a \n\t b  ", face(20), 500) == ["a b"]
    assert compose_clip.wrap("   ", face(20), 500) == []


def test_a_short_comment_is_set_in_the_largest_size() -> None:
    caption = compose_clip.fit_caption(
        "Hit!", max_width=900, max_height=400, sizes=(60, 50, 40)
    )

    assert caption.size == 60
    assert caption.lines == ("Hit!",)
    assert not caption.truncated


def test_a_longer_comment_is_set_smaller_until_it_fits_the_box() -> None:
    wide = compose_clip.fit_caption(
        COMMENT, max_width=900, max_height=170, sizes=(60, 50, 40, 30)
    )
    narrow = compose_clip.fit_caption(
        COMMENT, max_width=420, max_height=170, sizes=(60, 50, 40, 30)
    )

    assert wide.size > narrow.size
    for caption in (wide, narrow):
        assert not caption.truncated
        assert len(caption.lines) * caption.size * compose_clip.LINE_SPACING <= 170


def test_a_comment_nothing_fits_is_cut_with_an_ellipsis_at_the_smallest_size() -> None:
    caption = compose_clip.fit_caption(
        LONG_COMMENT, max_width=300, max_height=120, sizes=(40, 30, 20)
    )

    assert caption.truncated
    assert caption.size == 20
    assert caption.lines[-1].endswith("…")
    assert len(caption.lines) == int(120 // (20 * compose_clip.LINE_SPACING))
    assert all(face(20).getlength(line) <= 300 for line in caption.lines)


def test_a_caption_needs_a_size() -> None:
    with pytest.raises(compose_clip.ComposeError, match="font size"):
        compose_clip.fit_caption("x", max_width=1, max_height=1, sizes=())


# --- the palette


def test_the_palette_is_read_from_the_themes_colours() -> None:
    theme = {
        "background": ["#000000", "#102030", "#ffffff"],
        "ui": {
            "surface": "#161b2e",
            "text": "#e8ecf6",
            "textMuted": "#a9b3cc",
            "accent": "#7aa2ff",
        },
        "checkers": {"white": "#e9edf7", "black": "#b45309"},
    }

    palette = compose_clip.Palette.from_theme(theme)

    assert (palette.top, palette.bottom) == ((0, 0, 0), (255, 255, 255))
    assert palette.of("black") == (180, 83, 9)
    assert palette.of("white") == (233, 237, 247)


@pytest.mark.parametrize("theme", [{}, {"background": ["red"]}])
def test_a_theme_without_colours_is_refused(theme: dict[str, object]) -> None:
    with pytest.raises(compose_clip.ComposeError, match=r"theme\.json"):
        compose_clip.Palette.from_theme(theme)


# --- a clip at low resolution


def test_every_frame_and_the_two_cards_make_a_vertical_picture() -> None:
    pictures = compose_clip.compose(CLIP, [board()] * 4, width=WIDTH)

    assert len(pictures) == len(CLIP["frames"]) + 2
    assert {p.image.size for p in pictures} == {(WIDTH, WIDTH * 16 // 9)}
    assert [p.ms for p in pictures] == [TITLE_MS, 1400, 1000, 3000, 1700, END_MS]


def test_the_comment_is_drawn_under_the_roll_and_nowhere_else() -> None:
    spoken = make_clip([frame("move", 3000, COMMENT)])
    silent = make_clip([frame("move", 3000)])

    said = compose_clip.compose(spoken, [board()], width=WIDTH)[1].image
    quiet = compose_clip.compose(silent, [board()], width=WIDTH)[1].image

    height = said.height
    panel = int(height * 0.65)
    assert said.crop((0, 0, WIDTH, panel)) == quiet.crop((0, 0, WIDTH, panel))
    assert said.crop((0, panel, WIDTH, height)) != quiet.crop((0, panel, WIDTH, height))


@pytest.mark.parametrize("comment", [COMMENT, LONG_COMMENT])
def test_no_picture_puts_words_in_the_areas_the_platforms_cover(comment: str) -> None:
    clip = make_clip([frame("move", 3000, comment)])
    blank = compose_clip.Canvas(WIDTH, compose_clip.MIDNIGHT).image
    scale = WIDTH / compose_clip.BASE_WIDTH

    for picture in compose_clip.compose(clip, [board()], width=WIDTH):
        top = round(100 * scale)
        bottom = round((compose_clip.BASE_HEIGHT - 230) * scale)
        assert picture.image.crop((0, 0, WIDTH, top)) == blank.crop((0, 0, WIDTH, top))
        assert picture.image.crop((0, bottom, WIDTH, blank.height)) == blank.crop(
            (0, bottom, WIDTH, blank.height)
        )


def test_a_clip_that_stops_before_the_game_ends_says_so_on_its_end_card() -> None:
    boards = [board()] * 4
    done = compose_clip.compose(CLIP, boards, width=WIDTH)[-1].image
    cut = compose_clip.compose(
        make_clip(CLIP["frames"], complete=False), boards, width=WIDTH
    )[-1].image

    assert done != cut


def test_a_clip_without_a_hook_has_a_title_card_without_it() -> None:
    boards = [board()] * 4
    hooked = compose_clip.compose(CLIP, boards, width=WIDTH)[0].image
    plain = compose_clip.compose(
        make_clip(CLIP["frames"], hook=None), boards, width=WIDTH
    )[0].image

    assert hooked != plain


def test_a_board_for_each_frame_is_needed() -> None:
    with pytest.raises(compose_clip.ComposeError, match="4 frames but 1 board"):
        compose_clip.compose(CLIP, [board()], width=WIDTH)


def test_a_clip_longer_than_a_minute_is_refused() -> None:
    long = make_clip([frame("move", 58_000)])

    with pytest.raises(compose_clip.ComposeError, match=r"65\.0 s"):
        compose_clip.compose(long, [board()], width=WIDTH)


def test_the_pictures_are_written_as_an_animated_webp_with_their_times(
    tmp_path: Path,
) -> None:
    pictures = compose_clip.compose(CLIP, [board()] * 4, width=WIDTH)

    webp = compose_clip.write_outputs(pictures, tmp_path, "double-hit")

    with Image.open(webp) as animation:
        assert animation.format == "WEBP"
        assert animation.size == (WIDTH, WIDTH * 16 // 9)
        assert animation.n_frames == len(pictures)  # type: ignore[attr-defined]
        durations = []
        for index in range(animation.n_frames):  # type: ignore[attr-defined]
            animation.seek(index)
            animation.load()
            durations.append(animation.info["duration"])
    assert durations == [p.ms for p in pictures]
    timeline = json.loads((tmp_path / "timeline.json").read_text("utf-8"))
    assert [entry["ms"] for entry in timeline] == durations
    assert (tmp_path / timeline[0]["file"]).exists()
    assert "timeline" in (tmp_path / "player.html").read_text("utf-8")


def test_the_poster_is_the_picture_that_stays_longest_between_the_cards(
    tmp_path: Path,
) -> None:
    pictures = compose_clip.compose(CLIP, [board()] * 4, width=WIDTH)

    compose_clip.write_outputs(pictures, tmp_path, "x")

    with Image.open(tmp_path / "poster.png") as poster:
        assert poster.tobytes() == pictures[3].image.tobytes()


# --- the command


def write_boards(folder: Path, frames: int) -> None:
    """Write what the spec writes: the board of each frame, its list and the theme."""
    folder.mkdir()
    names = []
    for index in range(frames):
        name = f"board-{index}.png"
        board().save(folder / name)
        names.append(name)
    (folder / "boards.json").write_text(json.dumps(names), encoding="utf-8")
    theme = {
        "background": ["#0b1020", "#1b2a4a"],
        "ui": {
            "surface": "#161b2e",
            "text": "#e8ecf6",
            "textMuted": "#a9b3cc",
            "accent": "#7aa2ff",
        },
        "checkers": {"white": "#e9edf7", "black": "#b45309"},
    }
    (folder / "theme.json").write_text(json.dumps(theme), encoding="utf-8")


def test_the_command_composes_the_clip_the_spec_drew(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clip = tmp_path / "clip.json"
    clip.write_text(json.dumps(CLIP), encoding="utf-8")
    write_boards(tmp_path / "boards", len(CLIP["frames"]))
    out = tmp_path / "out"

    status = compose_clip.main(
        [
            str(clip),
            *("--boards", str(tmp_path / "boards"), "--out", str(out)),
            *("--width", str(WIDTH), "--name", "mini"),
        ]
    )

    assert status == 0
    assert (out / "mini.webp").stat().st_size > 0
    assert "mini.webp: 6 pictures, 14.1 s" in capsys.readouterr().out


def test_the_command_says_what_is_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clip = tmp_path / "clip.json"
    clip.write_text(json.dumps(CLIP), encoding="utf-8")
    write_boards(tmp_path / "boards", 1)

    status = compose_clip.main(
        [str(clip), "--boards", str(tmp_path / "boards"), "--out", str(tmp_path / "o")]
    )
    missing = compose_clip.main(
        [str(clip), "--boards", str(tmp_path / "none"), "--out", str(tmp_path / "o")]
    )

    assert (status, missing) == (2, 2)
    assert "1 pictures for 4 frames" in capsys.readouterr().err
