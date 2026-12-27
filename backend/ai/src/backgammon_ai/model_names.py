"""The names of the committed TD models, and where each one lives (spec BG-87, Q006).

The champion is committed in ``models/champion/`` and stays there. Every other TD model
has a name of its own and a folder of that name beside it, ``models/<name>/`` (ADR-019):

- ``td-raw-80``: the champion, under a name of the family: an alias, whose folder is
  ``champion/`` itself;
- ``td-raw-160``, ``td-expert-80``, ``td-expert-160``, ``td-expert-deep``: the four
  planned variants (:data:`PLANNED`), each one thing different from the champion: its
  hidden units, its encoding, or both, and a second hidden layer.

A name is ``td-`` and lower-case words, digits and hyphens. :func:`installed_models`
lists the models whose folder holds a manifest, and the arena registers each of them
as three bots, ``<name>-0ply``, ``<name>-1ply`` and ``<name>-2ply``
(:func:`bot_name`), shown as, say, "TD Expert 80, 1-ply" (:func:`display_name`).

This module reads no model and imports no numpy: the arena imports it to know which
bots exist, and loads a model only when a bot is built.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from backgammon_ai.errors import InvalidConfigurationError

__all__ = [
    "CHAMPION_FOLDER",
    "CHAMPION_NAME",
    "MODELS_FOLDER",
    "PLANNED",
    "PLIES",
    "Variant",
    "bot_name",
    "check_model_name",
    "display_name",
    "installed_models",
    "model_folder",
    "planned_variant",
]

MODELS_FOLDER: Final = Path(__file__).resolve().parent / "models"
"""The folder of the committed models: the champion's, and one for each named model."""

CHAMPION_FOLDER: Final = MODELS_FOLDER / "champion"
"""The folder of the committed champion."""

CHAMPION_NAME: Final = "td-raw-80"
"""The champion's name in the family of named models: its folder is ``champion/``."""

PLIES: Final = (0, 1, 2)
"""The depths of the bots of a named model."""

_MANIFEST: Final = "manifest.json"

_NAME: Final = re.compile(r"td-[a-z0-9]+(-[a-z0-9]+)*")
"""A model's name: ``td-`` and lower-case words of letters and digits, joined by
hyphens."""

_BOT_SUFFIX: Final = re.compile(r"-([0-2]ply|baseline)")
"""What a bot's name ends with, so that no model may be named to look like a bot."""


@dataclass(frozen=True, slots=True)
class Variant:
    """A planned model: its name and what it is built of.

    :param name: The model's name.
    :param display: How a person is shown it: "TD Expert 80".
    :param encoding: The name of the encoding it reads.
    :param hidden_layers: The units of each hidden layer.
    :param summary: One line on how it differs from the champion.
    """

    name: str
    display: str
    encoding: str
    hidden_layers: tuple[int, ...]
    summary: str


PLANNED: Final = (
    Variant(
        CHAMPION_NAME,
        "TD Raw 80",
        "tesauro-196-v1",
        (80,),
        "the champion: Tesauro's 196 inputs, 80 hidden units",
    ),
    Variant(
        "td-raw-160",
        "TD Raw 160",
        "tesauro-196-v1",
        (160,),
        "the champion's inputs, 160 hidden units",
    ),
    Variant(
        "td-expert-80",
        "TD Expert 80",
        "expert-v1",
        (80,),
        "the 196 raw inputs and 33 hand-crafted ones, 80 hidden units",
    ),
    Variant(
        "td-expert-160",
        "TD Expert 160",
        "expert-v1",
        (160,),
        "the expert inputs, 160 hidden units",
    ),
    Variant(
        "td-expert-deep",
        "TD Expert Deep",
        "expert-v1",
        (128, 64),
        "the expert inputs, two hidden layers of 128 and 64 units",
    ),
)
"""The five models of the family, in order: the champion's alias, then the variants
BG-88 trains."""


def check_model_name(name: str) -> None:
    """Refuse a name that cannot name a model.

    :param name: The name to check.
    :raises InvalidConfigurationError: If it is not ``td-`` and lower-case words, digits
        and hyphens, or ends like a bot's name (``-0ply``, ``-1ply``, ``-2ply``,
        ``-baseline``).

    >>> check_model_name("td-expert-80")
    >>> check_model_name("champion")
    Traceback (most recent call last):
        ...
    backgammon_ai.errors.InvalidConfigurationError: a model's name is td- and ...
    """
    if _NAME.fullmatch(name) is None or _BOT_SUFFIX.search(name) is not None:
        msg = (
            "a model's name is td- and lower-case words of letters and digits "
            f"joined by hyphens, such as td-expert-80, and does not end like a bot's "
            f"(-0ply, -1ply, -2ply, -baseline); not {name!r}"
        )
        raise InvalidConfigurationError(msg)


def planned_variant(name: str) -> Variant | None:
    """Return the planned variant called ``name``, or ``None`` if it is not one.

    >>> planned_variant("td-expert-deep").hidden_layers
    (128, 64)
    >>> planned_variant("td-mine") is None
    True
    """
    return next((variant for variant in PLANNED if variant.name == name), None)


def model_folder(name: str, models: Path = MODELS_FOLDER) -> Path:
    """Return the folder of the model called ``name``: ``champion/`` for its alias.

    :param name: The model's name.
    :param models: The folder of the models; the committed one by default.
    :raises InvalidConfigurationError: If the name cannot name a model.

    >>> model_folder("td-raw-80").name, model_folder("td-expert-80").name
    ('champion', 'td-expert-80')
    """
    check_model_name(name)
    return models / ("champion" if name == CHAMPION_NAME else name)


def installed_models(models: Path = MODELS_FOLDER) -> tuple[str, ...]:
    """Return the names of the models whose folder holds a manifest.

    The planned models come first, in their order, then any other named folder, sorted;
    a folder whose name cannot name a model is not one.

    :param models: The folder of the models; the committed one by default.
    """
    names = [
        variant.name
        for variant in PLANNED
        if (model_folder(variant.name, models) / _MANIFEST).is_file()
    ]
    others = (
        sorted(
            folder.name
            for folder in models.iterdir()
            if folder.is_dir()
            and _NAME.fullmatch(folder.name)
            and not _BOT_SUFFIX.search(folder.name)
            and planned_variant(folder.name) is None
            and (folder / _MANIFEST).is_file()
        )
        if models.is_dir()
        else []
    )
    return (*names, *others)


def bot_name(name: str, plies: int) -> str:
    """Return the arena's name of the bot that searches ``plies`` plies on a model.

    >>> bot_name("td-expert-80", 1)
    'td-expert-80-1ply'
    """
    return f"{name}-{plies}ply"


def display_name(name: str, plies: int | None = None) -> str:
    """Return how a person is shown a model, or its bot at ``plies``.

    :param name: The model's name.
    :param plies: The bot's depth, or ``None`` for the model alone.

    >>> display_name("td-expert-80", 1)
    'TD Expert 80, 1-ply'
    >>> display_name("td-raw-160")
    'TD Raw 160'
    >>> display_name("td-mine-v2")
    'TD Mine V2'
    """
    variant = planned_variant(name)
    shown = (
        variant.display
        if variant is not None
        else " ".join(
            ["TD", *(word.capitalize() for word in name.removeprefix("td-").split("-"))]
        )
    )
    return shown if plies is None else f"{shown}, {plies}-ply"
