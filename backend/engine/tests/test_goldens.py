"""The golden suite: generators against the hand-verified golden positions (Y406).

Each golden of ``contracts/fixtures/golden-positions.json`` lists every legal play of
one roll, worked out by hand (its description gives the reasoning). A generator
passes a golden when its plays end in exactly the positions that the expected plays
end in: the goldens pin down which plays are legal, while the unit tests pin down how
each play is written. Every generator in :data:`GENERATORS` must pass every golden.
"""

from collections.abc import Callable
from pathlib import Path

import pytest
from builders import notation
from goldens import (
    FORMAT,
    GOLDEN_FILE,
    VERSION,
    Golden,
    GoldenFileError,
    final_position,
    load_golden_file,
    written,
)

from backgammon_engine.board import Board
from backgammon_engine.codecs import decode_position_id, encode_position_id
from backgammon_engine.dice import Dice
from backgammon_engine.movegen import apply_play, legal_plays, reference_plays
from backgammon_engine.play import Play
from backgammon_engine.side import Side
from backgammon_engine.variants import STANDARD

type Generator = Callable[[Board, Side, Dice], tuple[Play, ...]]

LOADED = load_golden_file()
GOLDENS = LOADED.goldens

GENERATORS = [
    pytest.param(reference_plays, id="reference"),
    pytest.param(legal_plays, id="fast"),
]
"""The move generators the goldens check: the reference and the fast one (BG-9)."""


def golden_id(golden: Golden) -> str:
    """Name a parametrised case after its golden."""
    return golden.id


@pytest.mark.parametrize("generator", GENERATORS)
@pytest.mark.parametrize("golden", GOLDENS, ids=golden_id)
def test_the_generator_finds_exactly_the_hand_verified_plays(
    golden: Golden, generator: Generator
) -> None:
    plays = generator(golden.board, golden.side, golden.dice)
    found = {
        apply_play(golden.board, golden.side, play): notation(play.moves)
        for play in plays
    }
    expected = {final_position(golden, play): written(play) for play in golden.plays}

    missing = sorted(text for board, text in expected.items() if board not in found)
    unexpected = sorted(text for board, text in found.items() if board not in expected)
    assert (missing, unexpected) == ([], [])
    assert len(plays) == len(golden.plays)


# ------------------------------------------------------------------ the file itself


def test_the_file_is_a_board_fixture_file_of_version_1() -> None:
    # The frontend's board-fixture parser (BG-14) reads the same header.
    assert (LOADED.format, LOADED.version) == (FORMAT, VERSION)
    assert GOLDENS


def test_the_ids_are_unique() -> None:
    ids = [golden.id for golden in GOLDENS]

    assert len(set(ids)) == len(ids)


def test_every_rule_has_a_golden_and_every_golden_names_known_rules() -> None:
    named = {rule for golden in GOLDENS for rule in golden.rules}

    assert named == set(LOADED.rules)


@pytest.mark.parametrize("golden", GOLDENS, ids=golden_id)
def test_the_golden_is_a_standard_position_with_distinct_expected_plays(
    golden: Golden,
) -> None:
    # Building the board already checked 15 checkers a side and no shared point.
    finals = [final_position(golden, play) for play in golden.plays]

    assert golden.board.variant == STANDARD
    assert golden.description.strip()
    assert golden.rules
    assert len(set(finals)) == len(finals)


@pytest.mark.parametrize("golden", GOLDENS, ids=golden_id)
def test_the_golden_carries_the_position_id_of_its_board(golden: Golden) -> None:
    # The roller is on roll (spec BG-11, Q013); the field must follow the board.
    expected = encode_position_id(golden.board, golden.side)

    assert golden.position_id == expected, (
        f'{golden.id}: write "position_id": "{expected}" after its dice'
    )
    assert decode_position_id(expected, golden.side) == golden.board


# ------------------------------------------------------------------ the loader


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        pytest.param(
            ('"version": 1', '"version": 2'),
            "version 1, got 'backgammon-board-fixtures' 2",
            id="another version",
        ),
        pytest.param(
            ('"id": "opening-6-5"', '"id": "Opening 6-5"'),
            r"fixtures\[0\]\.id: expected a kebab-case id",
            id="an id that is not kebab-case",
        ),
        pytest.param(
            ('"values": [6, 5]', '"values": [6, 7]'),
            r"fixtures\[0\]\.dice\.values\[1\]: expected a die from 1 to 6, got 7",
            id="a die out of range",
        ),
        pytest.param(
            ("[[24, 18], [18, 13]]", "[[24, 18], [18, 13, 1]]"),
            r"fixtures\[0\]\.plays\[0\]\[1\]: expected \[from, to\]",
            id="a move that is not a pair",
        ),
        pytest.param(
            ('"position_id": "4HPwATDgc/ABMA"', '"position_id": 14'),
            r"fixtures\[0\]\.position_id: expected a non-empty string, got 14",
            id="a Position ID that is not a string",
        ),
    ],
)
def test_the_loader_names_the_faulty_field(
    tmp_path: Path, edit: tuple[str, str], message: str
) -> None:
    original, replacement = edit
    text = GOLDEN_FILE.read_text(encoding="utf-8")
    assert original in text
    broken = tmp_path / "golden-positions.json"
    broken.write_text(text.replace(original, replacement, 1), encoding="utf-8")

    with pytest.raises(GoldenFileError, match=message):
        load_golden_file(broken)
