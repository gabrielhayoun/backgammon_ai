"""The options both arena commands share: what is played, the seed and the rules.

The series command and the round-robin read the same options, and turn them into the
engine's :class:`~backgammon_engine.MatchSettings`, the one description of rules:

- ``--games N`` (``--matches N``): how many games, or with ``--length`` how many
  matches;
- ``--seed S``: the seed of the dice and the bots, drawn at random when it is not
  given;
- ``--duplicate``: play in pairs with the same dice and the sides swapped;
- ``--length N``: matches to N points, with the Crawford rule;
- ``--cube`` and ``--max-cube M``: let the bots double, up to M (64 by default);
- ``--json PATH``: write every match to a JSON file.

Each parser adds what is its own: ``--jacoby`` for money games, ``--workers`` for the
round-robin.
"""

import argparse
import secrets
from pathlib import Path
from typing import Final, TextIO

from backgammon_engine import DEFAULT_MAX_CUBE, MatchSettings, is_valid_cube_value

__all__ = [
    "MATCHES",
    "Arguments",
    "add_options",
    "draw_seed",
    "positive",
    "rules_from",
    "save_json",
]

MATCHES: Final = 20
"""How many matches a series, or each pair of a round-robin, plays unless told."""

_SEEDS: Final = 1_000_000
"""Seeds drawn when none is given are below this: short enough to type again."""

_USAGE_ERROR: Final = 2
"""The exit status of a usage error, as argparse's."""

_SMALLEST_MAX_CUBE: Final = 2
"""The smallest maximum cube that lets anyone double."""


class Arguments(argparse.Namespace):
    """The arguments both commands share, typed."""

    games: int | None
    seed: int | None
    duplicate: bool
    length: int | None
    cube: bool
    max_cube: int | None
    json: str | None


def positive(text: str) -> int:
    """Read a positive whole number, for ``--games`` and its kin.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    if not text.isdecimal() or int(text) < 1:
        msg = f"expected a positive whole number, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def _cube_limit(text: str) -> int:
    """Read the cube's maximum, a power of two of at least 2, for ``--max-cube``.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    if (
        not text.isdecimal()
        or int(text) < _SMALLEST_MAX_CUBE
        or not is_valid_cube_value(int(text))
    ):
        msg = f"expected a power of two of at least 2, such as 8 or 64, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return int(text)


def add_options(parser: argparse.ArgumentParser, *, games_help: str) -> None:
    """Add the shared options to ``parser``.

    :param parser: The command's parser.
    :param games_help: The help of ``--games``, which says what it counts and its
        default.
    """
    parser.add_argument(
        "--games",
        "--matches",
        dest="games",
        type=positive,
        metavar="N",
        help=games_help,
    )
    parser.add_argument(
        "--seed",
        type=int,
        metavar="S",
        help="the seed of the dice and the bots (default: drawn at random, and "
        "printed in the report)",
    )
    parser.add_argument(
        "--duplicate",
        action="store_true",
        help="play in pairs with the same dice, by game, and the sides swapped",
    )
    parser.add_argument(
        "--length",
        type=positive,
        metavar="N",
        help="play matches to N points, with the Crawford rule",
    )
    parser.add_argument(
        "--cube",
        action="store_true",
        help="let the bots turn the doubling cube",
    )
    parser.add_argument(
        "--max-cube",
        dest="max_cube",
        type=_cube_limit,
        metavar="M",
        help=f"the highest value the cube may reach (default: {DEFAULT_MAX_CUBE}); "
        "needs --cube",
    )
    parser.add_argument(
        "--json",
        metavar="PATH",
        help="write every match to PATH as JSON, in the order it was played",
    )


def rules_from(
    arguments: Arguments,
    parser: argparse.ArgumentParser,
    *,
    length: int | None,
    jacoby: bool = False,
) -> MatchSettings:
    """Return the rules the options ask for.

    It exits through ``parser.error`` when the options do not go together.

    :param arguments: The parsed arguments.
    :param parser: The command's parser, which reports the error.
    :param length: The match's length, or ``None`` for money games.
    :param jacoby: Whether the Jacoby rule is asked for.
    """
    if arguments.max_cube is not None and not arguments.cube:
        parser.error("--max-cube needs --cube: without the cube nobody doubles")
    if jacoby and (not arguments.cube or length is not None):
        parser.error(
            "--jacoby is for money games with the cube: use --cube, no --length"
        )
    return MatchSettings(
        length=length,
        crawford=length is not None,
        jacoby=jacoby,
        max_cube=(arguments.max_cube or DEFAULT_MAX_CUBE) if arguments.cube else 1,
    )


def draw_seed(seed: int | None) -> int:
    """Return ``seed``, or a seed drawn at random, short enough to type again."""
    return secrets.randbelow(_SEEDS) if seed is None else seed


def save_json(path: str, text: str, errors: TextIO, program: str) -> int:
    """Write the JSON log to ``path``, or say on ``errors`` why it cannot be.

    :param path: Where to write the file; it is replaced if it exists.
    :param text: The document.
    :param errors: Where the error is written.
    :param program: The command's name, which starts the error line.
    :return: 0 once written, 2 when the file cannot be written.
    """
    try:
        Path(path).write_text(text, encoding="utf-8")
    except OSError as error:
        errors.write(f"{program}: error: cannot write {path}: {error.strerror}\n")
        return _USAGE_ERROR
    return 0
