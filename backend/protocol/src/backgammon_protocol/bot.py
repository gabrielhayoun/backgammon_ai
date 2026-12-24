"""The Bot API's messages and bodies: what an outside bot and the server say (BG-50).

An outside bot holds a client seat, like a browser (ADR-005), and acts through the same
game commands (:data:`~backgammon_protocol.messages.CommandMessage`), under the same
``cmd_id`` and ``turn_id`` rules. It plays through one of two transports:

- the **bot socket** ``/ws/bot``, one connection for all its matches. The bot sends a
  :data:`BotClientMessage`: ``hello`` once it connects, then each command in a
  ``command`` envelope that names its match. The server sends a
  :data:`BotServerMessage`: a ``decision`` for each decision the bot owes, in any of its
  matches, and an ``ack`` or an ``error`` for each command;
- the **REST long-poll pair**: ``GET /api/v1/bot/decisions`` answers
  :class:`BotDecisions`, and ``POST /api/v1/bot/matches/{match_id}/commands`` takes a
  command as it is and answers the same ``ack`` (or the REST refusal).

A decision carries what a bot needs and no more: the match view, and for a play the
legal plays as a numbered list, whose ids are the leaves of the legal-move graph
(ADR-003). The bot socket sends no events.

>>> hello = parse_bot_client_message('{"type": "hello", "protocol_version": 2}')
>>> type(hello).__name__, hello.protocol_version
('BotHelloMessage', 2)
"""

from typing import Annotated, Final, Literal, Self

from pydantic import AwareDatetime, Field, TypeAdapter, model_validator

from backgammon_protocol.base import WireModel
from backgammon_protocol.graph import PlayView
from backgammon_protocol.messages import (
    CommandMessage,
    check_decision_actions,
    parse_frame,
)
from backgammon_protocol.rest import MatchFormat
from backgammon_protocol.snapshot import MatchView
from backgammon_protocol.vocabulary import (
    CommandId,
    CommandType,
    DecisionKind,
    ErrorCode,
    Identifier,
    Side,
    TurnId,
)

__all__ = [
    "BotAckMessage",
    "BotClientMessage",
    "BotCommandMessage",
    "BotDecision",
    "BotDecisions",
    "BotErrorMessage",
    "BotHelloMessage",
    "BotMatchRequest",
    "BotServerMessage",
    "parse_bot_client_message",
    "parse_bot_server_message",
]

# --------------------------------------------------------------------- the bot's


class BotHelloMessage(WireModel):
    """The first message of a bot socket: the version of the protocol the bot speaks.

    A bot socket serves every match of its bot, so it names no ``last_seq``: the server
    answers with every decision the bot owes now.
    """

    type: Literal["hello"]
    protocol_version: int = Field(ge=1)
    """The version of the protocol the bot speaks."""


class BotCommandMessage(WireModel):
    """A game command for one of the bot's matches, on the bot socket."""

    type: Literal["command"]
    match_id: Identifier
    """The match the command acts on."""

    command: CommandMessage
    """The command, exactly as a browser sends it: its ``cmd_id`` and ``turn_id``."""


type BotClientMessage = Annotated[
    BotHelloMessage | BotCommandMessage, Field(discriminator="type")
]
"""Every message a bot sends on its socket, discriminated on ``type``."""

# --------------------------------------------------------------------- the server's


class BotDecision(WireModel):
    """A decision one of the bot's seats owes, with what the bot needs to make it.

    The Bot API sends it on the bot socket and lists it in :class:`BotDecisions`.
    """

    type: Literal["decision"]
    match_id: Identifier
    """The match that awaits the decision."""

    turn_id: TurnId
    """The decision's id, which the answering command echoes; it is also the ``seq`` of
    the last event folded into ``state``."""

    side: Side
    """The side the bot plays in that match."""

    kind: DecisionKind
    """What the bot must decide."""

    actions: tuple[CommandType, ...] = Field(min_length=1)
    """The types of the commands the bot may send now, in canonical order."""

    state: MatchView
    """The match as it stands."""

    plays: tuple[PlayView, ...] | None
    """For a play decision, every legal play in play-id order: the bot answers with the
    id of one in ``submit_play``. ``null`` otherwise."""

    deadline: AwareDatetime | None
    """When the decision times out, if it does; ``null`` otherwise."""

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        """Refuse plays without a play decision, a play without plays, wrong actions."""
        if self.kind == "play" and not self.plays:
            msg = "a play decision lists the legal plays"
            raise ValueError(msg)
        if self.kind != "play" and self.plays is not None:
            msg = f"only a play decision lists plays, not a {self.kind} decision"
            raise ValueError(msg)
        check_decision_actions(self.kind, self.actions)
        return self


class BotAckMessage(WireModel):
    """A command was applied, or had been applied already.

    The bot socket sends it, and ``POST /api/v1/bot/matches/{match_id}/commands``
    answers it.
    """

    type: Literal["ack"]
    match_id: Identifier
    """The command's match."""

    cmd_id: CommandId
    """The command's id."""

    duplicate: bool
    """``true`` when the command had been applied already and changed nothing now."""


class BotErrorMessage(WireModel):
    """A command or a frame of the bot socket was refused."""

    type: Literal["error"]
    match_id: Identifier | None
    """The refused command's match; ``null`` when the frame named none."""

    cmd_id: CommandId | None
    """The refused command's id; ``null`` when the frame had no readable one."""

    code: ErrorCode
    """Why it was refused."""

    message: str = Field(min_length=1)
    """What was wrong, in words, for logs and developers."""

    retry_after: Annotated[int, Field(ge=1)] | None
    """For ``LIMIT_REACHED``: the seconds to wait before sending again; ``null``
    otherwise."""


type BotServerMessage = Annotated[
    BotDecision | BotAckMessage | BotErrorMessage, Field(discriminator="type")
]
"""Every message the server sends on a bot socket, discriminated on ``type``."""

# --------------------------------------------------------------------- REST bodies


class BotDecisions(WireModel):
    """The decisions the bot owes: what ``GET /api/v1/bot/decisions`` answers."""

    decisions: tuple[BotDecision, ...]
    """Every decision the bot's seats owe, oldest match first; none when the wait ran
    out."""


class BotMatchRequest(WireModel):
    """Start a match against a built-in bot: ``POST /api/v1/bot/matches``."""

    opponent: Identifier
    """The user id of a built-in bot, one that plays inside the server, such as
    ``bot-random``."""

    format: MatchFormat
    """How the match is scored, as people's matches are."""


# --------------------------------------------------------------------- reading frames

_BOT_CLIENT_MESSAGES: Final = TypeAdapter[BotClientMessage](BotClientMessage)
_BOT_SERVER_MESSAGES: Final = TypeAdapter[BotServerMessage](BotServerMessage)


def parse_bot_client_message(data: str | bytes) -> BotClientMessage:
    """Read a frame a bot sent on its socket.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the bot's
        messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return parse_frame(_BOT_CLIENT_MESSAGES, data, "bot message")


def parse_bot_server_message(data: str | bytes) -> BotServerMessage:
    """Read a frame the server sent on a bot socket.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the server's
        bot messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return parse_frame(_BOT_SERVER_MESSAGES, data, "bot server message")
