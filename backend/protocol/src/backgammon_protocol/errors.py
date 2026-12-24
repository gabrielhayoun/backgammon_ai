"""The protocol's exceptions, in one hierarchy rooted in :class:`ProtocolError`.

- :class:`InvalidMessageError` reports a frame that is not a valid message of the union
  it was read as. It carries the frame's command id when one could be read, so that the
  server can answer the command with an ``error`` that names it.
- :class:`NoDecisionError` reports a request for the decision of a side that has
  nothing to decide.

Both are also :class:`ValueError` instances.
"""

from uuid import UUID

__all__ = ["InvalidMessageError", "NoDecisionError", "ProtocolError"]


class ProtocolError(Exception):
    """Base class of every error the protocol raises on purpose."""


class InvalidMessageError(ProtocolError, ValueError):
    """A frame is not a valid message: not JSON, or not one of the union's messages.

    :param message: What is wrong with the frame.
    :param cmd_id: The frame's command id, when it has a valid one; ``None`` otherwise.
    :param match_id: The frame's match id, when it has a valid one, as a bot's command
        envelope does; ``None`` otherwise.
    """

    def __init__(
        self,
        message: str,
        *,
        cmd_id: UUID | None = None,
        match_id: str | None = None,
    ) -> None:
        """Record the message and the ids."""
        super().__init__(message)
        self.cmd_id = cmd_id
        """The command id of the frame, if it could be read."""
        self.match_id = match_id
        """The match id of the frame, if it could be read."""


class NoDecisionError(ProtocolError, ValueError):
    """A side was asked for a decision while it has nothing to decide."""
