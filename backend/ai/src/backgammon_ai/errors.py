"""The AI package's exceptions, in one hierarchy rooted in :class:`AiError`.

Every error the package raises on purpose is an :class:`AiError`, so a caller can
catch all of them with one ``except`` clause, or one kind precisely:

- :class:`InvalidRequestError`, :class:`InvalidDecisionError` and
  :class:`InvalidConfigurationError` report a value built from data that breaks its
  rules: a decision request that does not describe a decision the match awaits, a
  decision its request does not allow, or an agent, a pool or the arena set up with
  a setting it cannot work with. Like the engine's invalid values, they are also
  :class:`ValueError` instances.
- :class:`NotationError` reports a text that names no single legal play
  (:mod:`backgammon_ai.notation`); it is a :class:`ValueError` too.
- :class:`PolicyPoolError` and its subclasses report why the process pool could not
  bring back a policy's decision: the deadline passed
  (:class:`DeadlineExceededError`), a worker died (:class:`WorkerLostError`), the
  policy failed (:class:`PolicyFailedError`) or the pool is closed
  (:class:`PoolClosedError`). An agent answers each of them with its fallback.

The arena adds its own branch, rooted in
:class:`~backgammon_ai.arena.errors.ArenaError`.
"""

__all__ = [
    "AiError",
    "DeadlineExceededError",
    "InvalidConfigurationError",
    "InvalidDecisionError",
    "InvalidRequestError",
    "NotationError",
    "PolicyFailedError",
    "PolicyPoolError",
    "PoolClosedError",
    "WorkerLostError",
]


class AiError(Exception):
    """Base class of every error the AI package raises on purpose."""


class InvalidRequestError(AiError, ValueError):
    """A decision request does not describe a decision the match awaits.

    The match has no game in progress, its phase awaits no seat's decision, the
    actions allowed do not fit the kind of decision, or the plays are missing or out
    of place. It is also raised when a request is asked for something it does not
    hold, such as the level of a resignation that was not offered.
    """


class InvalidDecisionError(AiError, ValueError):
    """A decision breaks its own rule, or its request does not allow it.

    A play needs a play id and nothing else may have one; an id is never negative.
    Against a request, the action must be one of the actions allowed, and a play id
    must name one of the request's plays.
    """


class InvalidConfigurationError(AiError, ValueError):
    """An agent, a pool or the arena was given a setting it cannot work with.

    An agent's deadline must be a positive number of seconds, and a pool needs at
    least one worker. An arena series plays at least one game, and whole pairs when
    the dice are duplicated; a registry of bots refuses a name twice, the reserved
    name ``human``, and a name that cannot be typed on a command line.
    """


class NotationError(AiError, ValueError):
    """A text names no single legal play.

    The text is not written in backgammon notation, no legal play has the moves it
    writes, or several do. The message says which, and how to write the play.
    """


class PolicyPoolError(AiError):
    """The process pool could not bring back the policy's decision.

    An agent that runs its policy in the pool answers every subclass with its
    fallback policy's decision.
    """


class DeadlineExceededError(PolicyPoolError):
    """The deadline passed before the policy's decision came back."""


class WorkerLostError(PolicyPoolError):
    """A worker process died, or was stopped, before it could answer."""


class PolicyFailedError(PolicyPoolError):
    """The policy raised, gave an answer its request does not allow, or was unpicklable.

    The worker itself is fine: it goes on serving other decisions.
    """


class PoolClosedError(PolicyPoolError):
    """The pool is closed: it runs no more decisions."""
