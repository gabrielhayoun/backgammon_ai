"""The WebSocket messages: two unions discriminated on ``type`` (ADR-005; BG-19 M003).

A client sends a :data:`ClientMessage`: ``hello`` once it connects, then game
commands. Every game command (:class:`GameCommand`) carries a ``cmd_id``, a UUIDv7 the
client creates, so a command sent twice is applied once, and the ``turn_id`` of the
decision it answers, so a late command is refused as stale (``STALE_TURN``). The game
commands alone make the union :data:`CommandMessage`, which the Bot API takes too, as a
REST body and inside the bot socket's envelope (BG-50).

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
from backgammon_protocol.commentary import (
    MAX_EVENT_COMMENTARY,
    MAX_SNAPSHOT_COMMENTARY,
    CommentaryView,
    check_commentary_seqs,
)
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
    Identifier,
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
    "CommandMessage",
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
    "check_decision_actions",
    "parse_client_message",
    "parse_frame",
    "parse_server_message",
]

PROTOCOL_VERSION: Final = 2
"""The version of the message set, bumped by every breaking change (BG-19, Q003): 2
since the Bot API added ``LIMIT_REACHED`` to the error codes (BG-50, Q003)."""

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

type CommandMessage = Annotated[
    RollMessage
    | SubmitPlayMessage
    | OfferDoubleMessage
    | RespondDoubleMessage
    | OfferResignMessage
    | RespondResignMessage
    | ReadyMessage,
    Field(discriminator="type"),
]
"""Every game command, discriminated on ``type``: every client message but ``hello``.

The Bot API takes one as the body of ``POST /api/v1/bot/matches/{match_id}/commands``,
and inside the bot socket's ``command`` envelope (BG-50)."""

# --------------------------------------------------------------------- server messages


class SnapshotMessage(WireModel):
    """The whole match, after a reconnect that missed too many events, or a resync."""

    type: Literal["snapshot"]
    snapshot: MatchSnapshot
    """The match, at the ``seq`` it names."""

    commentary: tuple[CommentaryView, ...] = Field(max_length=MAX_SNAPSHOT_COMMENTARY)
    """The most recent lines the bots said (at most 20), oldest first, so that a client
    that skipped events still sees what was just said (spec BG-66). Always written;
    empty when nothing was said."""

    @model_validator(mode="after")
    def _check_commentary(self) -> Self:
        """Refuse a line from after the snapshot, or out of order."""
        check_commentary_seqs(self.commentary, seq=self.snapshot.seq, exact=False)
        seqs = [line.seq for line in self.commentary]
        if seqs != sorted(seqs):
            msg = "the commentary of a snapshot comes in the order of the log"
            raise ValueError(msg)
        return self


class EventMessage(WireModel):
    """One event of the match's log, and the match after it."""

    type: Literal["event"]
    seq: int = Field(ge=1)
    """The event's position in the match's log, from 1, without gaps."""

    event: MatchEvent
    """What happened."""

    state: MatchView
    """The match after the event: the client shows it as it is (Q006)."""

    commentary: tuple[CommentaryView, ...] = Field(max_length=MAX_EVENT_COMMENTARY)
    """What the bot that caused the event said with it (spec BG-66): plain text, to be
    rendered as text. Always written, and empty for most events. A client that
    reconnects receives the commentary of the events it missed with those events."""

    @model_validator(mode="after")
    def _check_commentary(self) -> Self:
        """Refuse a line that belongs to another event."""
        check_commentary_seqs(self.commentary, seq=self.seq, exact=True)
        return self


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
        check_decision_actions(self.kind, self.actions)
        return self


def check_decision_actions(
    kind: DecisionKind, actions: tuple[CommandType, ...]
) -> None:
    """Check that a decision of ``kind`` lists ``actions`` as the protocol allows.

    Each action once, only those :data:`DECISION_ACTIONS` gives the kind, and always the
    kind's own action, its first. The browser's ``decision_required`` and the Bot API's
    ``decision`` share the rule (BG-50).

    :param kind: What the side must decide.
    :param actions: The command types the decision lists.
    :raises ValueError: If ``actions`` breaks the rule; the message says how.

    >>> check_decision_actions("double", ("respond_double",))
    >>> check_decision_actions("double", ("roll",))
    Traceback (most recent call last):
    ...
    ValueError: a double decision allows ['respond_double'], not ['roll']
    """
    allowed = DECISION_ACTIONS[kind]
    repeated = sorted({action for action in actions if actions.count(action) > 1})
    if repeated:
        msg = f"a decision lists each action once; {repeated} appear twice"
        raise ValueError(msg)
    foreign = [action for action in actions if action not in allowed]
    if foreign:
        msg = f"a {kind} decision allows {list(allowed)}, not {foreign}"
        raise ValueError(msg)
    if allowed[0] not in actions:
        msg = f"a {kind} decision always lists {allowed[0]!r}"
        raise ValueError(msg)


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


class _WithCommand(BaseModel):
    """Any JSON object whose ``command`` has a valid ``cmd_id``: a bot's envelope."""

    model_config = ConfigDict(strict=True, extra="ignore")
    command: _WithCommandId


class _WithMatchId(BaseModel):
    """Any JSON object with a valid ``match_id``: a bot's envelope."""

    model_config = ConfigDict(strict=True, extra="ignore")
    match_id: Identifier


def parse_client_message(data: str | bytes) -> ClientMessage:
    """Read a frame a client sent.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the client
        messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return parse_frame(_CLIENT_MESSAGES, data, "client message")


def parse_server_message(data: str | bytes) -> ServerMessage:
    """Read a frame the server sent.

    :param data: The frame's JSON text.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not one of the server
        messages; the error carries the frame's ``cmd_id`` when it has a valid one.
    """
    return parse_frame(_SERVER_MESSAGES, data, "server message")


def parse_frame[T](adapter: TypeAdapter[T], data: str | bytes, kind: str) -> T:
    """Validate a frame in JSON mode with ``adapter``, or explain why it is no message.

    Every parser of the protocol reads frames this way: strict JSON mode, and an error
    that names the frame's first problems and carries the ids still readable in it.

    :param adapter: The union or model the frame must be.
    :param data: The frame's JSON text.
    :param kind: What the frame should be, for the message: ``client message``.
    :return: The message.
    :raises InvalidMessageError: If the frame is not JSON, or not a valid ``kind``; the
        error carries a valid ``cmd_id`` of the frame, or of its ``command``, and a
        valid ``match_id``, when it has them.
    """
    try:
        return adapter.validate_json(data)
    except ValidationError as error:
        problems = [
            f"{'.'.join(str(part) for part in detail['loc']) or 'the frame'}: "
            f"{detail['msg']}"
            for detail in error.errors(include_url=False)[:_PROBLEMS_SHOWN]
        ]
        message = f"not a valid {kind}: {'; '.join(problems)}"
        raise InvalidMessageError(
            message, cmd_id=_command_id(data), match_id=_match_id(data)
        ) from error


def _command_id(data: str | bytes) -> UUID | None:
    """Return the frame's ``cmd_id``, or its command's, if valid; ``None`` otherwise."""
    try:
        return _WithCommandId.model_validate_json(data).cmd_id
    except ValidationError:
        pass
    try:
        return _WithCommand.model_validate_json(data).command.cmd_id
    except ValidationError:
        return None


def _match_id(data: str | bytes) -> str | None:
    """Return the frame's ``match_id`` if it has a valid one, ``None`` otherwise."""
    try:
        return _WithMatchId.model_validate_json(data).match_id
    except ValidationError:
        return None
