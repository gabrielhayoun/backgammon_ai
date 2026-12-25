"""What can go wrong between a bot and the Bot API, as one hierarchy (BG-51, F001).

Everything the SDK raises on purpose is a :class:`BotSdkError`, so that a caller catches
what it can act on and lets the rest through. The runner retries two kinds and stops on
the others:

- :class:`ConnectionLostError` and :class:`TooManyCallsError` are *transient*: the same
  call, with the same command id, may be made again (later, for a limit);
- :class:`TokenRejectedError`, :class:`UnsupportedVersionError`,
  :class:`ProtocolViolationError`, :class:`InvalidChoiceError` and
  :class:`CommandRefusedError` are not: something must change before the bot can go on.

No message holds the bot's token.
"""

from typing import Final

from backgammon_protocol import ErrorCode

__all__ = [
    "BotSdkError",
    "CommandRefusedError",
    "ConnectionLostError",
    "InvalidChoiceError",
    "InvalidServerUrlError",
    "ProtocolViolationError",
    "TokenRejectedError",
    "TooManyCallsError",
    "UnsupportedVersionError",
]


_WHAT_TO_DO: Final = (
    "the server refused the bot token: it is missing, malformed, unknown or revoked; "
    "ask the operator for a new one"
)


class BotSdkError(Exception):
    """The base of every error the SDK raises on purpose."""


class InvalidServerUrlError(BotSdkError, ValueError):
    """The server's address is not an ``http://`` or ``https://`` URL."""


class ConnectionLostError(BotSdkError):
    """The call got no answer: the network failed, the server stopped, a socket closed.

    The call may or may not have reached the server, so a command that met it is sent
    again with the same ``cmd_id``, which the server applies once.
    """


class TooManyCallsError(BotSdkError):
    """The server refused the call because the bot's token made too many lately.

    The refused call was not run, so it may be repeated after the wait.

    :param message: What was refused.
    :param retry_after: The seconds to wait, as the server said; ``None`` when it did
        not say (a socket refused at its handshake).
    """

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        """Keep the wait the server asked for."""
        super().__init__(message)
        self.retry_after = retry_after
        """The seconds the server asks the bot to wait; ``None`` when it said none."""


class TokenRejectedError(BotSdkError):
    """The server does not accept the bot's token: ask the operator for another.

    :param message: What to tell the person who runs the bot; a sentence that says what
        the token may be and who to ask, by default.
    """

    def __init__(self, message: str = _WHAT_TO_DO) -> None:
        """Say what to do, since the token itself is never repeated."""
        super().__init__(message)


class UnsupportedVersionError(BotSdkError):
    """The server does not speak the protocol version the SDK pins: upgrade the SDK."""


class ProtocolViolationError(BotSdkError):
    """The SDK and the server disagree about the protocol.

    A reply the SDK's models refuse, or a frame the server found too long.
    """


class InvalidChoiceError(BotSdkError):
    """A bot answered with something that is not among the decision's choices."""


class CommandRefusedError(BotSdkError):
    """The server refused a command or a request, and repeating it would not help.

    :param code: The server's stable code for the refusal.
    :param message: The server's words.
    """

    def __init__(self, code: ErrorCode, message: str) -> None:
        """Keep the server's code beside its words."""
        super().__init__(f"{code}: {message}")
        self.code: ErrorCode = code
        """The server's code, such as ``STALE_TURN`` or ``WRONG_PHASE``."""
        self.message = message
        """The server's words, without the code."""
