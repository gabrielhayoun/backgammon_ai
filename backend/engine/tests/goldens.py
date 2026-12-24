"""The golden positions: hand-verified positions with every legal play of their roll.

The tests import this module as ``goldens`` (the root ``pyproject.toml`` puts the
engine's tests folder on pytest's ``pythonpath``). It reads
``contracts/fixtures/golden-positions.json``, in board fixture format version 1 as
described in ``contracts/README.md``, checks its shape, and turns each fixture into
typed engine values. The engine itself never reads files (ADR-002).
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Final

from strategies import relocate

from backgammon_engine.board import Board
from backgammon_engine.dice import DIE_FACES, Dice, DieFace
from backgammon_engine.points import BAR, OFF, SLOTS, Point
from backgammon_engine.side import Side

GOLDEN_FILE: Final = (
    Path(__file__).resolve().parents[3]
    / "contracts"
    / "fixtures"
    / "golden-positions.json"
)
"""Where the goldens live, from the repository root."""

FORMAT: Final = "backgammon-board-fixtures"
"""The format every board fixture file declares."""

VERSION: Final = 1
"""The version of the format this loader reads."""

ID_PATTERN: Final = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
"""A fixture id: kebab-case, as the frontend's parser requires."""

_PAIR: Final = 2

type Move = tuple[Point, Point]
"""A checker move of an expected play: where it starts and where it ends."""

type ExpectedPlay = tuple[Move, ...]
"""An expected play: its checker moves, in an order in which they can be played."""


class GoldenFileError(ValueError):
    """The golden file does not have the shape of board fixture format version 1."""


@dataclass(frozen=True, slots=True)
class Golden:
    """One golden position: a board, the side to move, its roll and every legal play.

    :param id: The fixture's id.
    :param description: The position and why its plays are the legal ones.
    :param rules: The rules the golden pins down.
    :param board: The position.
    :param side: The side to move: the fixture's ``dice.roller``.
    :param dice: The roll.
    :param plays: Every legal play, as checker moves in ``side``'s numbering.
    :param position_id: The GNU Backgammon Position ID of ``board`` with ``side`` on
        roll, or ``None`` if the fixture does not give it (spec BG-11, Q013).
    """

    id: str
    description: str
    rules: tuple[str, ...]
    board: Board
    side: Side
    dice: Dice
    plays: tuple[ExpectedPlay, ...]
    position_id: str | None


@dataclass(frozen=True, slots=True)
class GoldenFile:
    """The golden file: its header, its rule vocabulary and its goldens.

    :param format: The declared format.
    :param version: The declared version.
    :param rules: Every rule tag, with the rule it names.
    :param goldens: The goldens, in file order.
    """

    format: str
    version: int
    rules: Mapping[str, str]
    goldens: tuple[Golden, ...]


def load_golden_file(path: Path = GOLDEN_FILE) -> GoldenFile:
    """Read and check the golden file.

    :param path: The file to read; the repository's golden file by default.
    :return: The file's header, rule vocabulary and goldens.
    :raises GoldenFileError: If the file does not have the expected shape; the
        message names the faulty field.
    """
    root = _object(json.loads(path.read_text(encoding="utf-8")), "file")
    file_format = _text(root.get("format"), "format")
    version = _integer(root.get("version"), "version")
    if (file_format, version) != (FORMAT, VERSION):
        msg = f"expected {FORMAT!r} version {VERSION}, got {file_format!r} {version}"
        raise GoldenFileError(msg)
    rules = {
        tag: _text(text, f"rules.{tag}")
        for tag, text in _object(root.get("rules"), "rules").items()
    }
    entries = _array(root.get("fixtures"), "fixtures")
    if not entries:
        msg = "fixtures: expected at least one fixture"
        raise GoldenFileError(msg)
    goldens = tuple(
        _golden(entry, f"fixtures[{index}]") for index, entry in enumerate(entries)
    )
    return GoldenFile(
        format=file_format,
        version=version,
        rules=MappingProxyType(rules),
        goldens=goldens,
    )


def final_position(golden: Golden, play: ExpectedPlay) -> Board:
    """Return the board after an expected play, moving checkers one at a time.

    The moves are applied with the tests' own ``relocate``, which moves a checker
    and hits a lone opposing checker, independently of the engine's rules.

    :param golden: The golden the play belongs to.
    :param play: One of its expected plays.
    """
    board = golden.board
    for source, target in play:
        board = relocate(board, golden.side, source, target)
    return board


def written(play: ExpectedPlay) -> str:
    """Write an expected play as text, such as ``bar/22 13/7`` or ``6/off``."""

    def slot(point: Point) -> str:
        return {BAR: "bar", OFF: "off"}.get(point, str(point))

    return " ".join(f"{slot(source)}/{slot(target)}" for source, target in play)


def _golden(value: object, where: str) -> Golden:
    fixture = _object(value, where)
    golden_id = _text(fixture.get("id"), f"{where}.id")
    if not ID_PATTERN.fullmatch(golden_id):
        msg = f"{where}.id: expected a kebab-case id, got {golden_id!r}"
        raise GoldenFileError(msg)
    checkers = _object(fixture.get("checkers"), f"{where}.checkers")
    dice = _object(fixture.get("dice"), f"{where}.dice")
    roller = _text(dice.get("roller"), f"{where}.dice.roller")
    if roller not in {side.value for side in Side}:
        msg = f"{where}.dice.roller: expected 'white' or 'black', got {roller!r}"
        raise GoldenFileError(msg)
    values = _array(dice.get("values"), f"{where}.dice.values")
    if len(values) != _PAIR:
        msg = f"{where}.dice.values: expected two dice, got {len(values)}"
        raise GoldenFileError(msg)
    plays = _array(fixture.get("plays"), f"{where}.plays")
    position_id = fixture.get("position_id")
    return Golden(
        id=golden_id,
        description=_text(fixture.get("description"), f"{where}.description"),
        rules=tuple(
            _text(rule, f"{where}.rules[{index}]")
            for index, rule in enumerate(_array(fixture.get("rules"), f"{where}.rules"))
        ),
        board=Board(
            white=_counts(checkers.get("white"), f"{where}.checkers.white"),
            black=_counts(checkers.get("black"), f"{where}.checkers.black"),
        ),
        side=Side(roller),
        dice=Dice(
            _face(values[0], f"{where}.dice.values[0]"),
            _face(values[1], f"{where}.dice.values[1]"),
        ),
        plays=tuple(
            _play(play, f"{where}.plays[{index}]") for index, play in enumerate(plays)
        ),
        position_id=(
            None if position_id is None else _text(position_id, f"{where}.position_id")
        ),
    )


def _play(value: object, where: str) -> ExpectedPlay:
    moves: list[Move] = []
    for index, item in enumerate(_array(value, where)):
        pair = _array(item, f"{where}[{index}]")
        if len(pair) != _PAIR:
            msg = f"{where}[{index}]: expected [from, to], got {pair!r}"
            raise GoldenFileError(msg)
        source, target = (
            _slot(slot, f"{where}[{index}][{end}]") for end, slot in enumerate(pair)
        )
        moves.append((source, target))
    return tuple(moves)


def _counts(value: object, where: str) -> tuple[int, ...]:
    counts = tuple(
        _integer(count, f"{where}[{slot}]")
        for slot, count in enumerate(_array(value, where))
    )
    if len(counts) != SLOTS:
        msg = f"{where}: expected {SLOTS} counts, got {len(counts)}"
        raise GoldenFileError(msg)
    return counts


def _slot(value: object, where: str) -> Point:
    slot = _integer(value, where)
    if not OFF <= slot <= BAR:
        msg = f"{where}: expected a slot from 0 (off) to 25 (the bar), got {slot}"
        raise GoldenFileError(msg)
    return Point(slot)


def _face(value: object, where: str) -> DieFace:
    face = _integer(value, where)
    if face not in DIE_FACES:
        msg = f"{where}: expected a die from 1 to 6, got {face}"
        raise GoldenFileError(msg)
    return DIE_FACES[DIE_FACES.index(face)]


def _object(value: object, where: str) -> dict[str, object]:
    if not isinstance(value, dict):
        msg = f"{where}: expected an object, got {value!r}"
        raise GoldenFileError(msg)
    return {str(key): item for key, item in value.items()}


def _array(value: object, where: str) -> list[object]:
    if not isinstance(value, list):
        msg = f"{where}: expected an array, got {value!r}"
        raise GoldenFileError(msg)
    return list(value)


def _integer(value: object, where: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        msg = f"{where}: expected an integer, got {value!r}"
        raise GoldenFileError(msg)
    return value


def _text(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        msg = f"{where}: expected a non-empty string, got {value!r}"
        raise GoldenFileError(msg)
    return value
