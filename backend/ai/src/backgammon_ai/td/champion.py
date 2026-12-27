"""The committed champion: where it lives, and how to load it.

The first champion, and every later one, is committed in the package, under
``backgammon_ai/models/champion/`` (spec BG-55, Q009), so that the server's image
carries it. Three files:

- ``weights.npz`` and ``manifest.json``: a float32 model of format 2, about 65 KB,
  whose manifest holds the summary of the gate it passed
  (:class:`~backgammon_ai.td.model.GatingSummary`);
- ``gating-report.json``: the full report of that gate, written by
  ``backgammon-promote`` (the ``backgammon_training`` package) beside the model.

A later champion replaces the three files; the repository's history is the history of
champions. The other committed models, the named variants (BG-87), live in folders of
their own beside it (:mod:`backgammon_ai.model_names`) and never replace it. The bots
of the ladder (BG-56) load it with :func:`load_champion`, once, when they are built.
"""

from pathlib import Path
from typing import Final

from backgammon_ai.model_names import CHAMPION_FOLDER
from backgammon_ai.td.errors import ModelFormatError
from backgammon_ai.td.model import MANIFEST_FILE, Model, load_model

__all__ = ["CHAMPION_FOLDER", "REPORT_FILE", "has_champion", "load_champion"]

REPORT_FILE: Final = "gating-report.json"
"""The name of the gating report that sits beside a champion's model."""


def has_champion(folder: Path = CHAMPION_FOLDER) -> bool:
    """Return whether ``folder`` holds a champion's manifest, to be read.

    :param folder: The champion's folder; the committed one by default.
    """
    return (folder / MANIFEST_FILE).is_file()


def load_champion(folder: Path = CHAMPION_FOLDER) -> Model:
    """Load the champion in ``folder``, refusing a model that has not passed a gate.

    :param folder: The champion's folder; the committed one by default.
    :return: The model, in float32 as stored, its network in float64, with its gating
        summary.
    :raises ~backgammon_ai.td.errors.ModelFileError: If the folder holds no model this
        code reads, or the model's manifest is of format 1: a champion carries the
        summary of its gate.
    """
    model = load_model(folder)
    if model.gating is None:
        msg = (
            f"{folder}: a model of format 1, with no gating summary: a champion has "
            "passed a gate (backgammon-gate, then backgammon-promote)"
        )
        raise ModelFormatError(msg)
    return model
