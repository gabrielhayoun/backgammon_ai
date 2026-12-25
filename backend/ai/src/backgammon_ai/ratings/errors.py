"""The ratings' exceptions: one branch of the AI package's hierarchy.

Every error the ratings raise on purpose is a :class:`RatingsError`, and so an
:class:`~backgammon_ai.errors.AiError`:

- :class:`InvalidRatingsError`: a ratings document, or a match, is not what the format
  says (also a :class:`ValueError`);
- :class:`RunAlreadyRatedError`: a run is already in the history it would be added to.
"""

from backgammon_ai.errors import AiError

__all__ = ["InvalidRatingsError", "RatingsError", "RunAlreadyRatedError"]


class RatingsError(AiError):
    """Base class of every error the ratings raise on purpose."""


class InvalidRatingsError(RatingsError, ValueError):
    """A ratings document, or a match to rate, is not valid.

    The message says what is wrong and where: the document's format or version, a
    missing or unknown field, a value of the wrong kind or out of range, a history that
    does not add up to its bot's totals, or a match that cannot be rated.
    """


class RunAlreadyRatedError(RatingsError):
    """A run is already in the history: rating it again would count its matches twice.

    A run is known by the digest of its match log.
    """
