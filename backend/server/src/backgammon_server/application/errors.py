"""The application's errors, in one hierarchy rooted in :class:`ApplicationError`.

The use cases raise them for what the application decides; the delivery layer maps them
to statuses and error codes (BG-23, BG-24), coarsely by group or one by one:

- :class:`AuthenticationError`: no valid session or bot token stands behind the request;
- :class:`PermissionDeniedError`: the principal may not do this, for lack of a role or
  of a seat, or because the page that asks is not on the allowlist
  (:class:`OriginNotAllowedError`, BG-52);
- :class:`NotFoundError`: a match, a bot or a user does not exist;
- :class:`StaleTurnError`: a command acts on a decision that has already been taken
  (``STALE_TURN``, ADR-005);
- :class:`ConflictError`: a write conflicts with what the store has committed: another
  command was recorded first, or an id is taken. The repository ports raise them, and
  :class:`~backgammon_server.application.handle_turn_command.HandleTurnCommand` answers
  them itself;
- :class:`MatchSessionClosedError`: the match's session stopped before it could answer,
  because the server is shutting down;
- :class:`BotUnavailableError`: a built-in bot of the catalogue cannot play now (its
  model cannot be loaded, BG-63);
- :class:`InvalidBotMatchError` and :class:`BotRetiredError`: the operator asked for a
  match that cannot be set up between those bots (BG-60);
- :class:`LimitReachedError`: an abuse limit refused the call (``LIMIT_REACHED``,
  BG-50): too many calls in a while (:class:`RateLimitedError`), or too many matches in
  progress (:class:`TooManyMatchesError`).

The engine's own refusals (``IllegalCommandError`` and its subclasses, and
``UnknownPlayError``) are not wrapped: they reach the caller unchanged, after the unit
of work has rolled back, so that each keeps its precise type.
"""

from datetime import timedelta

from backgammon_server.application.ids import TurnId

__all__ = [
    "ApplicationError",
    "AuthenticationError",
    "BotNotFoundError",
    "BotRetiredError",
    "BotTokenNotFoundError",
    "BotUnavailableError",
    "ConflictError",
    "DuplicateCommandError",
    "DuplicateIdError",
    "InvalidBotMatchError",
    "InvalidBotNameError",
    "InvalidBotTokenError",
    "LimitReachedError",
    "MatchNotFoundError",
    "MatchSessionClosedError",
    "NotAParticipantError",
    "NotFoundError",
    "OriginNotAllowedError",
    "PermissionDeniedError",
    "RateLimitedError",
    "RevokedBotTokenError",
    "RoleRequiredError",
    "SessionExpiredError",
    "SessionNotFoundError",
    "StaleTurnError",
    "TooManyMatchesError",
    "UserNotFoundError",
    "VersionConflictError",
]


class ApplicationError(Exception):
    """Base class of every error the application raises on purpose."""


class AuthenticationError(ApplicationError):
    """No valid session stands behind the request."""


class SessionNotFoundError(AuthenticationError):
    """The session id names no session, or a session whose user is gone."""


class SessionExpiredError(AuthenticationError):
    """The session has expired."""


class InvalidBotTokenError(AuthenticationError):
    """The bot token is malformed, unknown, or stands for no bot any more.

    The message never holds the token, nor any part of it.
    """


class RevokedBotTokenError(AuthenticationError):
    """The bot token was revoked by the operator.

    The message never holds the token, nor any part of it.
    """


class PermissionDeniedError(ApplicationError):
    """The principal may not do what it asks."""


class OriginNotAllowedError(PermissionDeniedError):
    """The page that sent a state-changing request is not on the allowlist (BG-52).

    A cross-site page could otherwise change something with a visitor's cookie; the
    message names the setting that lists the allowed origins.
    """


class RoleRequiredError(PermissionDeniedError):
    """The principal lacks a role the use case requires, or is of the wrong kind."""


class NotAParticipantError(PermissionDeniedError):
    """The principal holds no seat in the match, and no role that lets it in."""


class NotFoundError(ApplicationError):
    """Something the use case needs does not exist."""


class MatchNotFoundError(NotFoundError):
    """No match has this id."""


class BotNotFoundError(NotFoundError):
    """No bot has this id: no user at all, or a user that is not a bot."""


class UserNotFoundError(NotFoundError):
    """No user has this id."""


class BotTokenNotFoundError(NotFoundError):
    """No bot token has this id or display prefix."""


class BotUnavailableError(ApplicationError):
    """A built-in bot of the catalogue cannot play now: the match is not started."""


class InvalidBotNameError(ApplicationError):
    """A bot's name or a token's label is empty, too long or not printable."""


class InvalidBotMatchError(ApplicationError):
    """The operator asked for a match that the bots it names cannot play (BG-60)."""


class BotRetiredError(ApplicationError):
    """An outside bot is retired: it holds tokens, and the operator revoked them all."""


class StaleTurnError(ApplicationError):
    """The command acts on a decision that has already been taken (``STALE_TURN``).

    :param current: The match's turn id now: the one its next command must carry.
    :param received: The turn id the command carried.
    """

    def __init__(self, *, current: TurnId, received: TurnId) -> None:
        """Keep both turn ids, and name them in the message."""
        self.current = current
        self.received = received
        super().__init__(
            f"the command acts on turn {received}, but the match is at turn "
            f"{current}: it was meant for a decision that has already been taken"
        )


class ConflictError(ApplicationError):
    """A write conflicts with what the store has committed."""


class VersionConflictError(ConflictError):
    """Events were appended after an expected version that is not the match's."""


class DuplicateCommandError(ConflictError):
    """The match has already recorded a command with this id."""


class DuplicateIdError(ConflictError):
    """A user, a session, a bot token or a match with this id (or key) is stored."""


class MatchSessionClosedError(ApplicationError):
    """The match's session has stopped, or the server's sessions are closed.

    It is raised for a command sent after the server began to shut down, and for one
    that was waiting, or running, when its session stopped. A running command may have
    been recorded: the client sends it again after reconnecting, with the same command
    id, and gets its outcome or the duplicate.
    """


class LimitReachedError(ApplicationError):
    """An abuse limit refused the call: it was not run (``LIMIT_REACHED``, BG-50)."""


class RateLimitedError(LimitReachedError):
    """Too many calls under one key in a while: try again after ``retry_after``.

    :param message: Which limit, in words; never a secret.
    :param retry_after: How long until a call under the same key is admitted again.
    :raises ValueError: If ``retry_after`` is not positive.
    """

    def __init__(self, message: str, *, retry_after: timedelta) -> None:
        """Keep the wait, and the message."""
        if retry_after <= timedelta(0):
            msg = f"a refused call waits a positive time, not {retry_after}"
            raise ValueError(msg)
        self.retry_after = retry_after
        super().__init__(message)


class TooManyMatchesError(LimitReachedError):
    """The principal already plays as many matches as it may at once: finish one."""
