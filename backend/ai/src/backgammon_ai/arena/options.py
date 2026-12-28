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
- ``--json PATH``: write every match to a JSON file;

and the options of the runs that ask a model (BG-82, :func:`add_llm_options`):

- ``--env-file PATH``: load the ``BG_*`` variables of a dotenv file, such as the API
  keys, without echoing them;
- ``--record DIR``: write every game to ``DIR`` as gzipped JSON Lines;
- ``--max-spend-usd N``: the most the LLM bots may spend, 100 dollars by default (the
  owner's 100 euros a day), counted with the other runs of the day;
- ``--strategy none|rag|primer``: the strategy notes the LLM bots read (BG-86), none
  by default;
- ``--spend-ledger PATH``: the file that remembers each day's spend.

Each parser adds what is its own: ``--jacoby`` for money games, ``--workers`` for the
round-robin.
"""

import argparse
import os
import secrets
from pathlib import Path
from typing import Final, TextIO

from backgammon_ai.arena.envfile import load_env_file
from backgammon_ai.errors import InvalidConfigurationError
from backgammon_engine import DEFAULT_MAX_CUBE, MatchSettings, is_valid_cube_value

__all__ = [
    "DEFAULT_MAX_SPEND_USD",
    "MATCHES",
    "STRATEGIES",
    "Arguments",
    "add_llm_options",
    "add_options",
    "draw_seed",
    "load_env",
    "positive",
    "rules_from",
    "save_json",
]

DEFAULT_MAX_SPEND_USD: Final = 100.0
"""The most the LLM bots may spend in a day unless told: the owner's cap of 100 euros
a day, read as 100 dollars, since prices are in dollars and that stays within it."""

STRATEGIES: Final = ("none", "rag", "primer", "advice", "examples", "explain")
"""The strategies an LLM bot may be run with (BG-86, BG-91): the words of
``--strategy``, which :func:`backgammon_ai.llm.parse_strategy` reads; the default,
``none``, is first."""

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
    env_file: str | None
    record: str | None
    max_spend_usd: float
    spend_ledger: str | None
    strategy: str
    strategy_corpus: str | None
    advisor: str | None
    examples_bank: str | None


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


def _money(text: str) -> float:
    """Read an amount of dollars, zero or more, for ``--max-spend-usd``.

    :raises argparse.ArgumentTypeError: If ``text`` is not one.
    """
    try:
        amount = float(text)
    except ValueError:
        amount = -1.0
    if not amount >= 0:
        msg = f"expected an amount of dollars, zero or more, not {text!r}"
        raise argparse.ArgumentTypeError(msg)
    return amount


def add_llm_options(parser: argparse.ArgumentParser) -> None:
    """Add the options of runs that record games and ask models to ``parser``."""
    parser.add_argument(
        "--env-file",
        dest="env_file",
        metavar="PATH",
        help="load the BG_* variables of a dotenv file (the API keys, say) into the "
        "environment, unless already set; their values are never shown",
    )
    parser.add_argument(
        "--record",
        metavar="DIR",
        help="write every game to DIR as gzipped JSON Lines: the dice, each decision "
        "and each LLM call's model, latency, tokens, cost and comment",
    )
    parser.add_argument(
        "--max-spend-usd",
        dest="max_spend_usd",
        type=_money,
        metavar="N",
        default=DEFAULT_MAX_SPEND_USD,
        help="the most the LLM bots may spend, in dollars, with the other runs of the "
        f"same UTC day (default: {DEFAULT_MAX_SPEND_USD:g}, for the owner's 100 euros "
        "a day); no new game starts once it would be passed",
    )
    parser.add_argument(
        "--strategy",
        choices=STRATEGIES,
        default=STRATEGIES[0],
        help="what the LLM bots read besides the position (BG-86, BG-91): none (the "
        "default), rag (the notes that fit each position, in the decision), primer "
        "(the whole corpus, in the cached system prompt), advice (an engine's top "
        "plays), examples (solved positions with the same roll) or explain (the "
        "engine plays and the model explains); the records note it",
    )
    parser.add_argument(
        "--strategy-corpus",
        dest="strategy_corpus",
        metavar="PATH",
        help="with --strategy rag, a folder of NN-topic.md sections to look in instead "
        "of the packaged notes (BG-90), such as a book kept on this machine; the "
        "records name its folder and a hash, never its text",
    )
    parser.add_argument(
        "--advisor",
        metavar="BOT",
        help="with --strategy advice or explain, the TD bot at 0 or 1 ply that ranks "
        "the plays (BG-91): td-0ply, td-1ply or <model>-0ply and <model>-1ply "
        "(default: td-expert-deep-1ply)",
    )
    parser.add_argument(
        "--examples-bank",
        dest="examples_bank",
        metavar="PATH",
        help="with --strategy examples, the bank of solved positions to show (BG-91), "
        "a .jsonl.gz file that backend/ai/scripts/example_bank.py writes",
    )
    parser.add_argument(
        "--spend-ledger",
        dest="spend_ledger",
        metavar="PATH",
        help="the file that remembers the spend of each day, shared by runs (default: "
        "backgammon-ai/llm-spend.json in the user's cache folder)",
    )


def load_env(arguments: Arguments, errors: TextIO, program: str) -> int | None:
    """Load ``--env-file`` into the process environment, if one is given.

    :param arguments: The parsed arguments.
    :param errors: Where an error is written.
    :param program: The command's name, which starts the error line.
    :return: ``None`` when the file loaded or none was given; 2 when it cannot be read.
    """
    if arguments.env_file is None:
        return None
    try:
        load_env_file(arguments.env_file, os.environ)
    except InvalidConfigurationError as error:
        errors.write(f"{program}: error: {error}\n")
        return _USAGE_ERROR
    return None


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
