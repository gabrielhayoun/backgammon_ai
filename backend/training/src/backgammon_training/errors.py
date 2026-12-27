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
- :class:`GatingReportError` reports a gating report that cannot be read: it is missing,
  is not JSON, or breaks the report's format.
- :class:`PromotionError` is the base of the four refusals of a promotion, each a kind
  of report that cannot promote its candidate: :class:`ForeignReportError` (it belongs
  to other weights), :class:`FailedGateError` (the candidate did not beat its
  opponent), :class:`ShortGateError` (it played too few games) and
  :class:`StaleReportError` (a newer report exists, or its opponent no longer
  reigns).

A model's own files raise the AI package's :class:`~backgammon_ai.td.ModelFileError`.
"""

__all__ = [
    "FailedGateError",
    "ForeignReportError",
    "GatingReportError",
    "InvalidResultError",
    "ModelNameError",
    "PromotionError",
    "RunFolderError",
    "ShortGateError",
    "StaleReportError",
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


class GatingReportError(TrainingError):
    """A gating report cannot be read: it is missing, not JSON, or breaks its format."""


class PromotionError(TrainingError):
    """A candidate cannot be promoted: base class of the five refusals.

    The message names the report and says what is wrong with it. Nothing is written
    when a promotion is refused.
    """


class ForeignReportError(PromotionError):
    """The report belongs to other weights than the candidate's.

    The candidate changed after it was gated, or the report is another model's.
    """


class FailedGateError(PromotionError):
    """The report's gate was not passed: the candidate did not beat its opponent."""


class ShortGateError(PromotionError):
    """The report's gate played fewer games than the gate's standard of 10,000."""


class ModelNameError(PromotionError):
    """The name a candidate is promoted to cannot be used (BG-87).

    It is not a model's name, it is the champion's alias (``td-raw-80``, which only a
    promotion to the champion's folder writes), or the candidate is not the shape the
    planned model of that name has.
    """


class StaleReportError(PromotionError):
    """The report is out of date.

    A newer report exists for the candidate, or the opponent it names is not the one
    that reigns now.
    """
