"""The WebSocket messages: two unions discriminated on ``type`` (ADR-005; BG-19 M003).

A client sends a :data:`ClientMessage`: ``hello`` once it connects, then game
commands. Every game command (:class:`GameCommand`) carries a ``cmd_id``, a UUIDv7 the
client creates, so a command sent twice is applied once, and the ``turn_id`` of the
decision it answers, so a late command is refused as stale (``STALE_TURN``).

The server sends a :data:`ServerMessage`: a ``snapshot`` or the missed ``event``
messages after ``hello``, then the events of the match as they happen, an ``ack`` or an
``error`` for every command, ``presence`` when a seat connects or disconnects, and
``decision_required`` to the side that must act.

Read frames with :func:`parse_client_message` and :func:`parse_server_message`, and
write a message with its ``model_dump_json()``:

>>> roll = parse_client_message(
...     '{"type": "roll", "cmd_id": "01940b2e-6a00-7123-8456-0123456789ab", '
...     '"turn_id": 7}'
... )
>>> type(roll).__name__, roll.turn_id
('RollMessage', 7)
>>> roll.model_dump_json()
'{"type":"roll","cmd_id":"01940b2e-6a00-7123-8456-0123456789ab","turn_id":7}'

:data:`PROTOCOL_VERSION` names this set of messages; ``hello`` keeps its shape in every
version, so the server can always read the version a client speaks (Q003).
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from backgammon_protocol.base import WireModel
from backgammon_protocol.errors import InvalidMessageError
from backgammon_protocol.events import MatchEvent
from backgammon_protocol.graph import PlayGraphView
from backgammon_protocol.snapshot import MatchSnapshot, MatchView
from backgammon_protocol.vocabulary import (
    CommandId,
    CommandType,
    DecisionKind,
    DoubleResponse,
    ErrorCode,
    PlayId,
    PresenceStatus,
    Side,
    TurnId,
    WinLevel,
)

__all__ = [
    "DECISION_ACTIONS",
    "PROTOCOL_VERSION",
    "AckMessage",
    "ClientMessage",
    "DecisionRequiredMessage",
    "ErrorMessage",
    "EventMessage",
    "GameCommand",
    "HelloMessage",
    "OfferDoubleMessage",
    "OfferResignMessage",
    "PresenceMessage",
    "ReadyMessage",
    "RespondDoubleMessage",
    "RespondResignMessage",
    "RollMessage",
    "ServerMessage",
    "SnapshotMessage",
    "SubmitPlayMessage",
    "parse_client_message",
    "parse_server_message",
]

PROTOCOL_VERSION: Final = 1
"""The version of the message set, bumped by every breaking change (BG-19, Q003)."""

# --------------------------------------------------------------------- client messages


class HelloMessage(WireModel):
    """The first message of a connection: the version spoken and the last event seen.

    The server answers with the events missed since ``last_seq``, or a snapshot when
    too many were missed, then re-sends the pending decision (ADR-005).
    """

    type: Literal["hello"]
    protocol_version: int = Field(ge=1)
    """The version of the protocol the client speaks."""

    last_seq: int = Field(ge=0)
    """The ``seq`` of the last event the client applied; 0 for none."""


class GameCommand(WireModel):
    """The base of the commands a seat sends to act on its match."""

    type: str
    """The command's type."""

    cmd_id: CommandId
    """The command's id, a UUIDv7 created by the client and kept when it is resent."""

    turn_id: TurnId
    """The ``turn_id`` of the decision the command answers."""


class RollMessage(GameCommand):
    """Roll the dice, at the start of the turn; the server draws them."""

    type: Literal["roll"]


class SubmitPlayMessage(GameCommand):
    """Play the dice: choose a legal play by the id of its leaf in the turn's graph."""

    type: Literal["submit_play"]
    play_id: PlayId
    """The id of the leaf the client reached."""


class OfferDoubleMessage(GameCommand):
    """Double: offer the opponent the cube at twice its value, before rolling."""

    type: Literal["offer_double"]


class RespondDoubleMessage(GameCommand):
    """Answer a double: take it, or drop it and concede the game."""

    type: Literal["respond_double"]
    response: DoubleResponse
    """``take`` to play on at twice the stake, ``drop`` to concede."""


class OfferResignMessage(GameCommand):
    """Offer to resign, on one's own turn, at a level."""

    type: Literal["offer_resign"]
    level: WinLevel
    """What the side concedes: a single game, a gammon or a backgammon."""


class RespondResignMessage(GameCommand):
    """Answer a resignation."""

    type: Literal["respond_resign"]
    accept: bool
    """``true`` to win the game at the level offered, ``false`` to play on."""


class ReadyMessage(GameCommand):
    """Be ready for the next game: the server rolls its opening."""

    type: Literal["ready"]


type ClientMessage = Annotated[
    HelloMessage
    | RollMessage
    | SubmitPlayMessage
    | OfferDoubleMessage
    | RespondDoubleMessage
    | OfferResignMessage
    | RespondResignMessage
    | ReadyMessage,
    Field(discriminator="type"),
]
"""Every message a client sends, discriminated on ``type``."""

# --------------------------------------------------------------------- server messages


class SnapshotMessage(WireModel):
    """The whole match, after a reconnect that missed too many events, or a resync."""

    type: Literal["snapshot"]
    snapshot: MatchSnapshot
    """The match, at the ``seq`` it names."""


class EventMessage(WireModel):
    """One event of the match's log, and the match after it."""

    type: Literal["event"]
    seq: int = Field(ge=1)
    """The event's position in the match's log, from 1, without gaps."""

    event: MatchEvent
    """What happened."""

    state: MatchView
    """The match after the event: the client shows it as it is (Q006)."""


class AckMessage(WireModel):
    """A command was applied, or had been applied already."""

    type: Literal["ack"]
    cmd_id: CommandId
    """The command's id."""

    duplicate: bool
    """``true`` when the command had been applied already and changed nothing now."""


class ErrorMessage(WireModel):
    """A command or a frame was refused."""

    type: Literal["error"]
    cmd_id: CommandId | None
    """The refused command's id; ``null`` when the frame had no readable one."""

    code: ErrorCode
    """Why it was refused."""

    message: str = Field(min_length=1)
    """What was wrong, in words, for logs and developers."""


class PresenceMessage(WireModel):
    """Which seats are connected, sent whenever that changes and after ``hello``."""

    type: Literal["presence"]
    white: PresenceStatus
    """Whether White's player is connected."""

    black: PresenceStatus
    """Whether Black's player is connected."""


DECISION_ACTIONS: Final[Mapping[DecisionKind, tuple[CommandType, ...]]] = (
    MappingProxyType(
        {
            "turn": ("roll", "offer_double", "offer_resign"),
            "play": ("submit_play", "offer_resign"),
            "double": ("respond_double",),
            "resignation": ("respond_resign",),
            "next_game": ("ready",),
        }
    )
)
"""The actions each kind of decision may list, in canonical order. The first is the
kind's own action, which every decision of that kind lists (spec BG-19, M008)."""


class DecisionRequiredMessage(WireModel):
    """The side that must act, what it must decide, and what it may send now.

    Only that side receives it. A play decision carries the legal-move graph of the
    roll; the client walks it and submits the id of the leaf it reaches (ADR-003).
    """

    type: Literal["decision_required"]
    turn_id: TurnId
    """The decision's id, which the answering command echoes."""

    side: Side
    """The side that must act; in hot-seat, one client holds both."""

    kind: DecisionKind
    """What the side must decide."""

    actions: tuple[CommandType, ...] = Field(min_length=1)
    """The types of the commands the side may send now, in canonical order."""

    graph: PlayGraphView | None
    """The legal-move graph of the roll, for a play decision; ``null`` otherwise."""

    deadline: AwareDatetime | None
    """When the decision times out, if it does; ``null`` otherwise."""

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        """Refuse a graph without a play, a play without a graph, or wrong actions."""
        if self.kind == "play" and self.graph is None:
            msg = "a play decision carries the graph of the roll"
            raise ValueError(msg)
        if self.kind != "play" and self.graph is not None:
            msg = f"only a play decision carries a graph, not a {self.kind} decision"
            raise ValueError(msg)
        allowed = DECISION_ACTIONS[self.kind]
        repeated = sorted(
            {action for action in self.actions if self.actions.count(action) > 1}
        )
        if repeated:
            msg = f"a decision lists each action once; {repeated} appear twice"
            raise ValueError(msg)
        foreign = [action for action in self.actions if action not in allowed]
        if foreign:
            msg = f"a {self.kind} decision allows {list(allowed)}, not {foreign}"
            raise ValueError(msg)
        if allowed[0] not in self.actions:
            msg = f"a {self.kind} decision always lists {allowed[0]!r}"
            raise ValueError(msg)
        return self


type ServerMessage = Annotated[
    SnapshotMessage
    | EventMessage
    | AckMessage
    | ErrorMessage
    | PresenceMessage
    | DecisionRequiredMessage,
    Field(discriminator="type"),
]
"""Every message the server sends, discriminated on ``type``."""

# --------------------------------------------------------------------- reading frames

_CLIENT_MESSAGES: Final = TypeAdapter[ClientMessage](ClientMessage)
_SERVER_MESSAGES: Final = TypeAdapter[ServerMessage](ServerMessage)

_PROBLEMS_SHOWN: Final = 3
"""How many of a frame's problems an error message names."""


class _WithCommandId(BaseModel):
    """Any JSON object with a valid ``cmd_id``: what is left to read of a bad frame."""

    model_config = ConfigDict(strict=True, extra="ignore")
    cmd_id: CommandId


def parse_client_message(data: str | bytes) -> ClientMessage:
    """Read a frame a client sent.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the client
        messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return _parse(_CLIENT_MESSAGES, data, "client message")


def parse_server_message(data: str | bytes) -> ServerMessage:
    """Read a frame the server sent.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the server
        messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return _parse(_SERVER_MESSAGES, data, "server message")


def _parse[T](adapter: TypeAdapter[T], data: str | bytes, kind: str) -> T:
    """Validate ``data`` in JSON mode, or raise :class:`InvalidMessageError`."""
    try:
        return adapter.validate_json(data)
    except ValidationError as error:
        problems = [
            f"{'.'.join(str(part) for part in detail['loc']) or 'the frame'}: "
            f"{detail['msg']}"
            for detail in error.errors(include_url=False)[:_PROBLEMS_SHOWN]
        ]
        message = f"not a valid {kind}: {'; '.join(problems)}"
        raise InvalidMessageError(message, cmd_id=_command_id(data)) from error


def _command_id(data: str | bytes) -> UUID | None:
    """Return the frame's ``cmd_id`` if it has a valid one, ``None`` otherwise."""
    try:
        return _WithCommandId.model_validate_json(data).cmd_id
    except ValidationError:
        return None
