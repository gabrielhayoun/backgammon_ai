"""The arena's exceptions: one branch of the AI package's hierarchy.

Every error the arena raises on purpose is an :class:`ArenaError`, and so an
:class:`~backgammon_ai.errors.AiError`:

- :class:`UnknownBotError`: no bot is registered under a name (also a
  :class:`LookupError`);
- :class:`EndlessGameError`: a game did not end within its bound of decisions;
- :class:`PlayerQuitError`: the person at the terminal quit, which stops the run;
- :class:`SpendLimitReachedError`: a run's spend reached its cap, which stops the run;
- :class:`InvalidSampleError`: a statistic was asked of a sample it cannot be computed
  from (also a :class:`ValueError`).

Settings the arena cannot work with, such as a series of no games, raise
:class:`~backgammon_ai.errors.InvalidConfigurationError`, like those of an agent or a
pool.
"""

from backgammon_ai.errors import AiError

__all__ = [
    "ArenaError",
    "EndlessGameError",
    "InvalidSampleError",
    "PlayerQuitError",
    "SpendLimitReachedError",
    "UnknownBotError",
]


class ArenaError(AiError):
    """Base class of every error the arena raises on purpose."""


class UnknownBotError(ArenaError, LookupError):
    """No bot is registered under the name asked for.

    The message lists the names that are registered.
    """


class EndlessGameError(ArenaError):
    """A game did not end within the bound of decisions it was given.

    No pair of legal players comes near the arena's default bound, so this points to a
    bot that keeps the game from progressing, or to a bound set too low.
    """


class PlayerQuitError(ArenaError):
    """The person at the terminal quit, or their input ended.

    The terminal seat raises it from inside the game loop; the command line catches
    it, and reports the games completed so far.
    """


class SpendLimitReachedError(ArenaError):
    """The run's spend reached its cap, so no further call to a model may be made.

    The spend guard raises it from inside the game loop, before a call; the command
    line catches it, and reports the games completed so far and what they cost.
    """


class InvalidSampleError(ArenaError, ValueError):
    """A statistic was asked of a sample it cannot be computed from.

    A proportion needs at least one trial and a number of successes between none and
    all of them; a mean's interval needs at least two values; a confidence lies
    strictly between 0 and 1; a summary needs at least one game, and whole pairs when
    the dice are duplicated.
    """
