"""The training package's exceptions, in one hierarchy rooted in :class:`TrainingError`.

Every error the package raises on purpose is a :class:`TrainingError`, so a caller can
catch all of them with one ``except`` clause, or one kind precisely:

- :class:`TrainingSettingsError` reports a setting, or a run's options, that cannot
  work: a learning rate that is not positive, a number of games that is not a multiple
  of the round, a checkpoint whose manifest holds no learner's settings. Like the
  engine's invalid values, it is also a :class:`ValueError`.
- :class:`InvalidResultError` reports a game result that is not 1, 2 or 3 points; it is
  a :class:`ValueError` too.
- :class:`UnfinishedGameError` reports a self-play game that did not end within its
  limit of moves.
- :class:`RunFolderError` reports a run folder that cannot be continued: it holds
  something that is not a run, or the run's seed or network does not match what the
  caller asked for.

A model's own files raise the AI package's :class:`~backgammon_ai.td.ModelFileError`.
"""

__all__ = [
    "InvalidResultError",
    "RunFolderError",
    "TrainingError",
    "TrainingSettingsError",
    "UnfinishedGameError",
]


class TrainingError(Exception):
    """Base class of every error the training package raises on purpose."""


class TrainingSettingsError(TrainingError, ValueError):
    """A setting, or an option of a run, is out of its range or of the wrong type."""


class InvalidResultError(TrainingError, ValueError):
    """A game result is not a win of 1, 2 or 3 points."""


class UnfinishedGameError(TrainingError):
    """A self-play game did not end within its limit of plies."""


class RunFolderError(TrainingError):
    """A run folder cannot be started or continued as asked."""
